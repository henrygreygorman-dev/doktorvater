# 10 — Roadmap after the MVP

The MVP (M0–M8, `08_mvp_spec.md`) is done and playable in the browser. This document plans the next stages. Each milestone has a goal, a spec and simulator targets. Numbers are first guesses for the simulator to tune, as before. Long-range ideas that aren't scheduled yet are in `11_expansions.md`; build nothing from there unless asked.

## Order and why

| Stage | Name | Why here |
|---|---|---|
| **Phase 0** | Consolidate | Fix what playtesting and the M8 read found before adding systems: noisy appointment prompts, sim speed, a balanced policy, ledger grouping. Small. |
| **M9** | People | Characters and relationships are where the game is strongest. Deepen them first: a real person panel, targeted interactions paid from the time budget, and stress. |
| **M10** | A bigger world of work | The lineage becomes most of German science (09, M8 read). Fix it the way history did: more universities and chairs, stronger NPC schools, and most doctors leaving academia for other careers. |
| **M11** | Breadth | More of the intellectual world: disciplines that emerge over time, more programs, fieldwork and archives, and bookmark starts in other fields. |
| **D1–D7** | Depth | Added 19 December 2026, after M11. Deepen what exists before the late game: currents and public reputation, culture and patrons, private replication and refutation, schools that split and die, richer advising and interactions, more disciplines, period campaigns (the Kulturkampf) and the wider German-speaking world. Specified in `12_depth.md`. |
| **M12** | 1914–1933 | Follows D7. The First World War, the postwar boycott, Weimar and the Notgemeinschaft. Needs a thin layer of foreign colleagues and the ledger's consequence tracing. Ends at 1933; the 1933 endgame gets its own design pass first. |

The full game's eventual end date is the mid-1960s (decided; see 01 and 09). Other countries come after M12 (see 11).

## Design rules for everything below

These come from playtesting and should hold as the game grows:

1. **Time is the root currency.** Every new system enters through the time budget. Other resources (money, favor, influence, equipment, students, Erudition) are stored time or multipliers on time, and gaining them is downstream of spending months. Exceptions are rare outside shocks: private means, inheritances, windfalls, catastrophes.
2. **Protect the squeeze.** Money, research and succession compete for the same months on different time horizons; that's why no strategy works everywhere. New features must not quietly relieve it. Phase 0 adds a metric to catch this.
3. **Show what the character would know.** Their own feelings and history: visible. Hidden facts about themselves (a vulnerability) and about others: estimates, with sources, as good as the relationship allows.
4. **The ledger stays hidden until the Reckoning** (decided).

---

## Phase 0 — Consolidate

### 0.1 Appointment prompts only when they matter

**Problem:** `_stake()` in `engine/systems/appointments.py` asks the player about any vacancy at their own university (any field), and any vacancy where *any* lineage member is a candidate. With lineages of 100–300, that's nearly every vacancy. The `vacancy_candidate` hook has the same problem.

**New rule.** A vacancy opens a lobbying decision only if at least one of these holds:
- it is at the player's university **and** in the player's discipline (or an adjacent one with adjacency ≥ 0.5 that year);
- the player is a candidate;
- a candidate is **close** to the player: their own doctoral student, a grand-student they advised (`months_advised_by_player > 0`), or a character they have played;
- a candidate is a **friend** (friendship ≥ 40) or **rival** (≤ −40) of the player;
- the player sits on the faculty and the vacancy is in a field where the player holds an academy seat or editorship (they'd be expected to have a view).

The `vacancy_candidate` hook ("someone writes to ask your frank opinion") follows the same closeness and friendship test.

Everything else goes into the log as a **one-line digest** at the end of the institutions phase, grouped per term: "Appointments: Kopp to the chair of chemistry at Heidelberg; Weber to Leipzig (your lineage)." Lineage members named in the digest are marked. Thresholds go in `balance.yaml` (`appointments.prompt_*`).

### 0.2 Sim speed: lazy views for policies

**Problem:** the runner calls `session.view(...)` every term for every policy, and the view materializes every published finding. That's about 60% of headless time (09, M6).

**Spec:**
- Make the expensive parts of `PlayerView` lazy: `findings`, `characters`, `problems`, `paradigms`, `workshop` become properties or accessors computed on first use and cached for that term. The UI behaves exactly as before.
- Add `view.held_findings` (the player's own held findings) so policies don't scan all findings to find them.
- Policies only touch `findings` on terms when they replicate.
- Keep the determinism tests; add a test that a lazy view and an eager view produce identical decisions over a 50-year headless game.
- **Target:** at least 2× faster headless games for school_builder. Report the before/after in 09.

If that isn't enough, a per-term cache of the view keyed on `state.date.index` is the next step.

### 0.3 A balanced policy

The founder publishes almost nothing under school_builder (median 2.5 findings), because advising and lecturing crowd out research. Add a **`career_arc`** policy that plays the way the design expects a good player to:
- research-heavy until about 40 (research 55%, read 10%, advise 15%, rest scutwork);
- shifting linearly to advising-heavy by 55 (research 25%, advise 40%);
- takes students from about 30, up to 4 at a time; generous credit to students, by-contribution to colleagues.

Also give `school_builder` a research floor (at least 25% research and reading) so it's a strategy, not a caricature.

Report `career_arc` alongside the others. Make it the default for balance reads: it's the closest to a real player. Also report **founder publications** and **played characters' publications** per game for every policy.

### 0.4 Squeeze metric

Report per game, for the played characters:
- terms in debt;
- terms in which the player was scooped or had a finding refuted;
- terms with no eligible heir (no living member above the affinity threshold);
- the share of terms in which two or more of those held at once.

Track these in every balance read from now on. A feature that drives them toward zero has made the game easier and duller.

### 0.5 Ledger omissions grouped

Lineages of 200 make long omission lists (09, M5 read).
- Add `LedgerEntry.source_event_id` (the event or decision that produced it).
- The Reckoning groups omissions with the same `source_event_id` and year: "**Berlin, 1880:** 12 members of your lineage kept their heads down" with the names expandable. Acts and knowing contributions are never grouped.
- Per-character ledger views stay ungrouped.

### 0.6 Presentation polish (anytime, cheap)

- **Typography:** load UnifrakturMaguntia (free, Google Fonts) for headings: the title, term banners, event titles, ministry decrees. Body text stays in a readable serif. No Fraktur body text.
- **Faust epigraphs:** German original as the main text, a plain English gloss below in a smaller roman face. Use only the public-domain German; the gloss is our own wording or a public-domain translation (Bayard Taylor, 1870–71), never a modern copyrighted translation.

| Screen | Line | Speaker |
|---|---|---|
| Title / new game | *Habe nun, ach! Philosophie, / Juristerei und Medizin, / Und leider auch Theologie / Durchaus studiert, mit heißem Bemühn.* | Faust |
| A played character dies | *Ach Gott! die Kunst ist lang; / Und kurz ist unser Leben.* | Wagner, the famulus |
| A finding refuted | *Es irrt der Mensch, solang er strebt.* | The Lord |
| A rival's attack | *Ich bin der Geist, der stets verneint!* | Mephistopheles |
| A student leaves the program; a paradigm falls | *Grau, teurer Freund, ist alle Theorie, / Und grün des Lebens goldner Baum.* | Mephistopheles, to a student |
| Stress from acting against conviction (M9) | *Zwei Seelen wohnen, ach! in meiner Brust.* | Faust |
| A program completed | *Verweile doch! du bist so schön!* | Faust's wager line |
| The Reckoning | *Wer immer strebend sich bemüht, / Den können wir erlösen.* | Angels, Part Two |

Epigraphs live in content (`content/epigraphs.yaml`: screen id, German, gloss, speaker) so more can be added.

### Phase 0 done when
Appointment prompts fire only under 0.1's rule; headless games run at least 2× faster; `career_arc` exists and is the default policy for reads; the squeeze metric and founder publications are reported; omissions are grouped; a balance read is recorded in 09.

---

## M9 — People

**Goal:** other characters become people you know, deal with and misread. Interactions cost time from the pools that already exist. Characters pay a felt price for acting against their nature or convictions.

### 9.1 What you know: the person panel

The browser already has a panel for any person. M9 makes it the player character's **knowledge**, with sources.

**Model:** `state.knowledge: dict[subject_id, list[Fact]]`, kept for the **player character only** (NPCs don't need it, which keeps it cheap).

```text
Fact
  subject_id
  kind: stat | trait | act | relationship | mood | work
  key                      # e.g. "insight", "courageous", "signed_1837", "friend:c123"
  value                    # number, word, or bool
  source: advised | collaborated | colleague | letter | visit | public | rumor | inherited
  via_id: str | None       # who told you, for letters and rumors
  term
  reliability: 0..1        # how far to trust it
```

**Where facts come from:**
- **Hidden stats:** the existing estimates, now tagged by source (advising, collaboration, reading their work, a letter's report).
- **Traits:** a trait becomes known when it visibly drives behaviour the player could see. An event choice in public; a credit split on a paper the player was on; a vote in the player's faculty; a refusal of the player's invitation. Each records its evidence: "Combative — attacked Weber's result, 1842." Hidden traits revealed in a crisis are recorded the same way. Without evidence, traits aren't shown.
- **Public record:** `marks` (events remembered) that were public become `public` facts for everyone: signatures, dismissals, scandals, chairs won and lost, prizes, priority fights.
- **Rumors:** correspondence brings second-hand facts with lower reliability, via a named friend. Rivals' rumors about each other can be wrong.
- **Bigotry still biases perception:** an antisemitic player character's estimates of Jewish scholars carry the existing bias, and the panel shows the biased estimate.

**Succession:** the heir starts from their own history (advising, collaboration, colleagues), then inherits the old player character's facts at reliability × 0.5, keeping whichever is better per key. The rival of thirty years may be the heir's friendly former examiner.

**Panel sections:** header (as publicly known); abilities (exact for public stats, ranges or words for hidden ones); traits with evidence; work (findings, confidence, venue); record; relationships (with you, with a short history of turning points; their known friends, rivals, advisor, students); state of mind (9.3); and **actions** (9.2).

### 9.2 Interactions paid from the pools

The allocation rows stay the single place where a life is divided. Targeted interactions **spend months from the matching pool**; whatever is left in the pool works passively as it does now.

| Pool | Targeted use | Leftover works as |
|---|---|---|
| Advise | Close mentoring of one student; "talk about their future"; sheltering; pushing a placement | General advising across students |
| Correspond | Letters to particular people | Background news; friendships kept up at a distance |
| Cultivate | Visits; introductions; courting a colleague's goodwill | Favor in general |
| Administration | Lobbying for or against; faculty politics | Influence in general |
| Research | Replicating, collaborating (existing) | Progress on your problem |

**Mechanics:**
- The player **queues** interactions from the person panel during a term. Each shows its pool, month cost and gate.
- At resolution, queued interactions are paid from their pool's months in order. If the pool runs out, the rest wait for next term (and say so).
- A targeted month is **more efficient** at its aim than a passive one: 2× the friendship gain of passive correspondence for the person written to, but nothing for anyone else.
- Distance matters: visits to another university cost 1 month and only happen in the vacation term; at your own university a conversation costs 0.25.
- Charm scales the outcome of social interactions; traits change who accepts and how.
- Some interactions **roll for a follow-up event** (a visit reveals that a friend is struggling; a request is answered coolly; a shared result is leaked). That's where most colleague texture comes from.
- Events can **demand months from a pool** ("a colleague's crisis takes the advising months you'd planned"). Unused months never carry over.

**First set of interactions** (`content/interactions.yaml`: id, pool, cost, gates, effects, follow-up events):

| Interaction | Pool, cost | Gate | Effect |
|---|---|---|---|
| Write to | Correspond 0.25 | Known person | Friendship +; refresh what you know of their problem and progress; small chance to learn a trait |
| Ask what they're working on | Correspond 0.25 | Friendship ≥ 0 | Their current problem and progress. Possessive or rival may mislead (reliability falls) |
| Share a result early | Correspond 0.25 | Your held finding | Friendship +; they may build on it; a Possessive or Jealous recipient may race you |
| Ask for a recommendation | Correspond 0.5 | Friendship ≥ 20; an open vacancy | Lobbying bonus for your candidate, scaled by their standing at that university |
| Gracious letter | Correspond 0.25 | After you beat or refute them | Rivalry eased; chance to win over their wavering students |
| Visit | Cultivate 1 (vacation) / 0.25 (same university) | Friendship ≥ −20 | Large friendship gain (Charm-scaled); several facts about them; follow-up events |
| Reconcile | Cultivate 0.5 | Friendship ≤ −20 | Repair, gated by Charm and traits (Honest helps, Vain and Combative resist); may be refused, and a refusal deepens it |
| Talk about their future | Advise 0.5 | Your student | Learn their ambitions and doubts; affinity +; reveals a hidden trait with some chance |
| Mentor closely | Advise 1–2 | Your student | Training and estimate sharpening concentrated on one student |
| Lure their student | Cultivate 0.5 | The student knows you | Chance the student switches to you; their advisor's friendship falls sharply; goes on the record |
| Lobby against | Administration 0.5 | A vacancy at your university | Lowers a candidate's standing; noticed with some chance (Respectability, friendship) |
| Invite to collaborate | (existing) | (existing) | (existing) |

NPCs use a simplified version: their correspondence and cultivation already move friendships passively; for M9, NPCs also *initiate* "ask for a recommendation", "lure their student" and "visit" toward the player at low rates, so the world comes to you.

### 9.3 Stress

**Model:** `Character.stress: float` (0–100), with levels at 25 / 50 / 75. A hidden `Character.vulnerability: float` (0–1, drawn at birth; higher for Melancholic) sets how readily stress turns into an episode.

**Sources** (`content/stress.yaml`, all first guesses):
- **Acting against temperament**, per month of allocation:

  | Trait | Costs stress | Relieves stress |
  |---|---|---|
  | Solitary | Cultivate, correspond; more than 3 students | Research and reading, especially in the vacation |
  | Gregarious | Terms with ≥ 80% research or reading | Cultivate, correspond, advising |
  | Generous | Choosing a self-serving split | Choosing a generous split |
  | Possessive | Generous split; sharing a result early | Self-serving split; holding a result |
  | Perfectionist | Rushing; publishing at once | Holding |
  | Prolific | Holding | Publishing |
  | Cautious | Signing, protesting, founding a hinge early | Keeping your head down |
  | Courageous | Keeping your head down | Taking a stand |
  | Combative | Gracious letters, reconciling | Replicating or refuting a rival |
  | Conciliatory | Lobbying against, refuting a friend | Reconciling |
  | Ambitious | Declining a call; being passed over | Winning a chair or office |
  | Contented | Accepting a call (moving) | Staying put |

- **Acting against conviction:** an event choice that cuts against the character's ideology costs `30 × conviction` (a lukewarm liberal shrugs; a fervent one pays). Content marks which options cut against which ideologies.
- **Circumstance:** debt (per term), Privatdozent years past five, being scooped, a refutation of your work (×2 if Vain), a rival's attack, a student's or friend's death, shattering events, exclusion rules applied to you, more than 4.5 months of scutwork in a term.
- **Recovery:** −8 per vacation term with no stressor, −3 per teaching term; a friend (≥ 40) at the same university −1 per term; relieving actions as in the table.

**Effects:**
- Level 1 (≥ 25): work-months × 0.95.
- Level 2 (≥ 50): × 0.85; each year a chance to acquire a **coping trait**: Drinker (relief −5/term, Rigor −1 per year held), Recluse (new: relief from Solitary activities, friendships fade faster), Irascible (new: relief from Combative ones, friendship losses ×1.5), or Melancholic (if not already).
- Level 3 (≥ 75): × 0.7; each term a chance of an **episode**, `vulnerability × 0.15`. An episode lasts 1–3 terms: work-months × 0.3, no lectures, no new students, decisions handled by defaults. Stress falls to 40 after it.
- **Episodes are not tied to Insight** (01). They are never presented as a reward.

**Others' episodes as decisions:** when a colleague at your university or a student has an episode, the player gets an event: cover their lectures (advise or administration months for 1–3 terms), keep their post open (favor), quietly reassign their student, or let the faculty push them out. Friends, Forbearance and the choice shape their recovery and the record.

**Acting against type can change you:** some event options are flagged `defining: true`. Taking a defining option against a trait (a Cautious character signing the 1837 protest) has a chance (0.3) to replace the trait with its opposite instead of only adding stress. Repeatedly acting against a trait in allocation (four years running) has a small yearly chance (0.05) of the same.

**Visibility (design rule 3):**
- The player's own stress, its level, and its sources this term: fully visible, with a short history.
- The player's own vulnerability: hidden.
- Others' stress: shown as a word ("at ease", "strained", "struggling", "at the end of their tether") with reliability by relationship: accurate for a student advised ≥ 1 month in the last year or a friend ≥ 60 at the same university; approximate for friends ≥ 40 or colleagues at your university; unknown otherwise. Charm adds a little accuracy. A low-Charm Solitary professor can miss his best student cracking.

**The price is shown at the moment of choice:**
- The allocation screen shows the projected stress change per term next to each row ("+3/term: you are Solitary").
- Event options show their stress effect ("Against your Cautious nature: +15 stress").
- The publish/hold/rush choice and credit-split choice show theirs.

**NPCs** accumulate stress by the same rules from their own allocations and choices. NPC decision weights include a mild aversion to stressful options, scaled by current stress.

### M9 done when
The person panel shows facts with sources and evidence; the twelve interactions work from the pools with follow-up events; stress, coping traits, episodes and others'-episode decisions work; the price of stress shows at every choice; the heir inherits knowledge at reduced reliability.

### M9 sim targets
- Most characters spend most terms at stress level 0–1; a played character acting in type rarely exceeds level 1.
- Policies don't change behaviour for stress (except `career_arc` avoiding sustained level 3), so reads show its cost: expect a few percent fewer work-months overall.
- Episodes: about 0–3 among played characters per game; coping traits on about 10–20% of long-lived professors.
- Squeeze metric (0.4) doesn't fall.

---

## M10 — A bigger world of work

**Goal:** German science is big and crowded enough that a great school is a great school, not the whole system; most doctors make lives outside the chairs; and those lives are playable.

### 10.1 More universities and chairs

Grow from 5 to about 15 universities, with historical founding and closing dates and their polities:

| Added | Polity | Notes |
|---|---|---|
| Halle | Prussia | Large, Protestant, early |
| Königsberg | Prussia | Mathematics seminar 1834 (Jacobi, Bessel) |
| Breslau | Prussia | Mixed confession |
| Bonn | Prussia | Founded 1818 |
| Jena | Saxe-Weimar | Small, liberal, cheap |
| Tübingen | Württemberg | Protestant theology, philology |
| Munich | Bavaria | At Landshut until 1826; Catholic |
| Würzburg | Bavaria | Catholic; later physics |
| Giessen | Hesse-Darmstadt | Liebig's laboratory from 1824 |
| Strasbourg | Reichsland | Founded 1872, richly funded showcase |

Kiel, Rostock, Greifswald, Erlangen and Freiburg can follow as small universities if performance allows.

- New polities in `world.yaml` (Bavaria, Württemberg, Hesse-Darmstadt, Saxe-Weimar, Reichsland), with generosity, activism and favored ideologies.
- Chairs per university scaled by size; catchments by confession and region.
- **Performance:** about 3× the NPC population. If headless games get too slow even after 0.2, simulate the smallest universities' NPCs once a year instead of every term (a "background tier"), promoting a character to full simulation when the player interacts with them.

### 10.2 Stronger NPC schools

The player dominates partly because NPCs are capped (Privatdozenten take no students; professors take at most two; 09, M2).
- **Eminent NPC professors build schools:** an NPC ordinarius with prestige in the top 15% of their field, or an institute, or Gregarious and Ambitious, may take up to 4–6 students and uses students as hands at the player's rates.
- NPC teachers **lobby harder** for their own students (use their favor fully for close students) and prefer placing them at friendly universities.
- NPC schools have names in the log and Lineage tab ("the Königsberg school") once they pass about 10 members, so the player sees rivals as dynasties.

### 10.3 Most doctors leave academia

Historically most doctors never held a chair.
- After the doctorate, each new doctor chooses: **habilitate** (become a Privatdozent) or **take a post outside the universities**. Base chance of leaving: about 0.5, higher without private means, for women (until 1920) and for those facing exclusion rules; lower for close students of eminent teachers and with high affinity.
- Privatdozenten who wait too long without a call increasingly leave too (existing drift, kept).
- **They stay in the lineage** and in the score: their work outside counts, and they can be heirs (as now).

### 10.4 Careers outside the chair

`content/careers.yaml`: id, name, years available, disciplines, income, **obligation months** (taken off the top like teaching), effects on research (per program or problem type), access (archives, corpus, equipment-like multipliers, field sites), Respectability, network effects, **students allowed** (0, or 1 at a time above a prestige threshold), and exits (calls back to a chair after a strong enough finding).

| Career | From | Income | Obligation | Gives | Costs |
|---|---|---|---|---|---|
| Gymnasium teacher | 1810 | Steady | High (2/term) | Summers; students later | Isolation; little prestige (Weierstrass) |
| Librarian / archivist | 1810 | Low | Medium | Corpus and archive access ×1.3 for philology and history; Erudition | Little prestige |
| Pastor | 1810 | Low | Medium | Languages; Respectability | Confessional constraints; few students |
| Ministry official | 1810 | Good | High | Influence over appointments and institutes; favor | Little research |
| Observatory or institute assistant | 1830s | Low | Medium | Equipment access at a university | Bound to a professor |
| Journalist / editor | 1810 | Variable | Medium | Charm; public reach | Rigor and Respectability with academics |
| Physician | 1810 | Good | High | Income; clinical data for physiology (M11) | Patients eat the budget |
| Industrial chemist | 1860s | Good | Medium | Money and apparatus; applied problems (dyes) | Secrecy (publication delayed); the firm steers problems |
| Government laboratory (PTR) | 1887 | Good | Medium | Equipment; stability | State priorities |
| Private scholar | 1810 | Private means | None | Complete freedom | Needs means; one student at most |

- A player character in a career gets the career's obligation instead of teaching, can be called to a chair, and keeps playing normally.
- **Commercialization (chemistry first):** from the 1860s, firms may offer a professor a **contract**: money per year in exchange for a share of research months on problems the firm names, a publication delay on those results, and a chance that students are hired away. Some dyestuff and applied problems yield income when solved. The ledger hooks for war use come in M12.

### 10.5 Women's work outside the universities

Women who complete the doctorate already leave the universities (M5). Now their work goes on:
- They take a career from 10.4 where rules allow (teacher at girls' schools, private scholar, assistant at observatories and institutes, translator, and abroad: Zurich, later American colleges).
- They keep researching and publishing; journal acceptance carries the content rules' penalties where history did.
- They count in the lineage, can take a student later where rules allow, and can be heirs.
- From 1920 they can habilitate (existing rule).

### M10 done when
About 15 universities with dates and polities; eminent NPCs build schools; most doctors leave academia; the careers table works for NPCs and the player, including calls back; chemistry contracts; women's careers outside the universities.

### M10 sim targets
- **Dominance:** by 1914, the player's lineage holds at most about a quarter to a third of the chairs in its home field under school_builder or career_arc, and at most about 20% of Nobel Prizes. A great school still dominates its own corner, as Gauss's line really did.
- About half of doctors leave academia within five years of the doctorate.
- Money doesn't pile up again; squeeze metric holds.
- Headless game time stays within 1.5× of the post-Phase-0 time.

---

## M11 — Breadth

**Goal:** the intellectual world grows during the game. New disciplines emerge; fields have more to work on; some research needs travel; and the player can start in another field.

### 11.1 Disciplines that emerge

`disciplines.yaml` gains `emerges`: years when it can appear, parent disciplines, and a trigger (a program milestone, a number of findings, or a founding chair). When it emerges, ministries begin funding chairs in it over the following decades; characters in the parents with enough work in its programs can move into it. First candidates, chosen because they play differently:

| Discipline | Emerges | From | Plays as |
|---|---|---|---|
| **History** | Present from the start (needs content) | — | Erudition, archives, the seminar (Ranke in Berlin from the 1830s) |
| **Physiology** | 1840s | Medicine and physics | Experimental, labs, a medical faculty |
| **Physical chemistry** | 1880s (Ostwald, Leipzig 1887) | Chemistry and physics | A split triggered by a program milestone |
| **Psychology** | 1879 (Wundt's laboratory, Leipzig) | Philosophy and physiology | Experimental, a fight over who owns it |

Philosophy and astronomy can follow. Each new discipline needs `stat_weights`, adjacency by year, and at least two programs.

### 11.2 More to work on

- At least four programs per discipline, each with 10–20 named problems and generators for minor ones.
- **Authoring tools** (content is now the bottleneck): `python -m doktorvater.tools.content` validates YAML (ids, dependencies, dates, cycles, unreachable problems) and prints each program's dependency tree with dates, so trees can be checked for anachronisms (no diamagnetism before 1845).

### 11.3 Fieldwork and archives

Problems can require **fieldwork**: `fieldwork: {kind: archive | dig | expedition | observation, terms, place, cost}`.
- **Committing** takes the character away for the whole period: research months go only to that problem; no lectures (a professor needs leave: a favor check with the ministry, or it costs Respectability), no advising, no lobbying; correspondence is slow (months count half, news arrives late).
- **Scales:** a vacation-term archive trip (1 term, cheap); a year in Italy or Greece (3 terms); a multi-year expedition (6–9 terms; Lepsius's Prussian expedition to Egypt ran 1842–45).
- **Payoffs:** problems only solvable this way; corpus findings; Erudition; Respectability for explorers; new problems and anomalies found on the way.
- **Events en route** (`events.yaml`, filtered by kind and place): illness, war, a manuscript in a monastery library, a local scholar who knows more than you, funding collapse, a find that overturns your program.
- **Students can go along** as hands: large affinity gains, training, and real risk.
- **Local collaborators** are characters with their own stats; the credit split for their work is the player's choice and goes to posterity. Coercive acquisition of objects (later, with empire) is a ledger matter.
- Officer and Craftsman backgrounds get perks in the field.

### 11.4 Bookmark starts

`scenario.yaml` becomes a list of bookmarks; a start screen picks one.

| Bookmark | Year | Place | Founder |
|---|---|---|---|
| The prince of mathematicians | 1810 | Göttingen | Mathematician-physicist (current) |
| The new university | 1810 | Berlin | Classical philologist |
| The laboratory | 1824 | Giessen | Chemist |
| The seminar | 1834 | Berlin | Historian |
| The new science | 1879 | Leipzig | Psychologist (needs 11.1) |

**Later starts need a populated world.** Generate it by running the simulation headless from 1810 with NPCs only, up to the bookmark's year, with a fixed seed per bookmark (cached), then inserting the founder with a backstory: an old advisor (emeritus), some prestige, a friend and a rival. Historical events before the start are skipped for the player.

### M11 done when
History, physiology, physical chemistry and psychology exist and emerge on schedule; each discipline has at least four programs; the content validator and tree printer exist; fieldwork works with events; five bookmarks start correctly.

---

## M12 — 1914 to 1933 (draft)

Needs its own design pass before the spec is final, like 1933 itself.

- **Extend the end date to 1933.** The Reckoning still comes at the end; the 1933 endgame and the mid-1960s ending are later stages (11).
- **A thin foreign layer:** a pool of NPC scholars in France, Britain, Russia and America, not playable: correspondents, co-authors, rivals, journal authors, prize nominees. Their friendships with German scholars are what 1870 and 1914 break.
- **War:** the Manifesto of the 93 (sign or refuse); volunteering, conscription, lobbying for lab assignments; service outcomes (death, trauma, changed politics, new skills); gas warfare for chemists (organize, contribute, refuse, keep quiet). Shattering events as in M5.
- **The ledger traces consequences:** findings used downstream (through the dependency graph) appear under their authors as consequences, not crimes; acts and knowing contributions under the people who did them (05 "The ledger"). `magnitude` used for the first time.
- **After the war:** the boycott of German science (1919–late 1920s); the inflation (the constant price level breaks: decide how); the Notgemeinschaft (1920) as a grant committee office; women's habilitation (existing rule).
