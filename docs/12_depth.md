# 12 — Depth: sharpening what's already there (D1–D7)

Written 19 December 2026, after M9–M11 were built and played. The next stages deepen the existing game before the late game: a world with weather (cultural and political currents), culture and patrons, a richer way to deal with other people's work, schools that split and die, livelier advising and friendships, more disciplines, and period campaigns (the Kulturkampf) in a wider German-speaking world.

These stages come **before M12 (1914–1933)** in `10_roadmap.md`. M12 stays as drafted there and follows D7. Build in order unless a stage says otherwise. Numbers are first guesses for the simulator to tune. **Field names are indicative**: follow the existing schemas in `content/*.yaml` and `engine/model.py`, and read the relevant systems (`events.py`, `programs.py`, `paradigms.py`, `lineage.py`, `relationships.py`, `appointments.py`) before changing them. Where this document reads like a new mechanism but the engine already has one (M7 strain, M9 knowledge facts, the M3 replication action), extend it; don't build a second one.

## Decisions taken in the design discussion

Veto any of these in `09_open_questions.md` if they turn out wrong.

1. **The world has weather.** A small layer of live debates ("currents") drives events, research fodder, friendship and rivalry, and a public reputation (D1).
2. **Real figures are landmarks; the academics stay fictional.** Artists, statesmen and a few patrons (Goethe, Hölderlin, Kleist, Schumann, Brahms, Wagner, Alexander von Humboldt and others) appear as scripted figures, not simulated characters. The scholars in the lineage remain invented (the Gauss-like founder stays "Lessner"). Real figures speak only through their documented works and episodes; no invented dialogue (rule 6 below).
3. **Replication is private first** (a noisy reading), and then a decision: sit, support, write privately, or attack (D3).
4. **Frontal refutation is rare.** It needs an important result and a reason to doubt it. Grudge plus poor judgment is the exception, not the rule (D3.7).
5. **Genealogy and school are different things.** Descent is permanent; a school is a live political unit that can split and die (D4).
6. **Philosophy resolves by reception cycles**, not by experiment (D6).
7. **Time stays the root currency.** Every new action costs months from a pool.
8. Order: currents first (D1), because later stages use them.

## Design rules added

These sit beside the four rules at the top of `10_roadmap.md`.

5. **Events grow from state.** An event fires because of who someone is, who they know, what they believe and what the world is arguing about, not on a flat roll. Every event has a relevance test and goes through the salience gate (D1.5), so the prompt-fatigue problem Phase 0 fixed does not return.
6. **Documented contact for real people.** Events with real historical figures rest on documented episodes (Hölderlin in the tower in Tübingen; the Dresden barricades of May 1849; Humboldt's lectures of 1827–28). Figures act through what they did and made; the game never puts invented speeches or opinions in their mouths. Epigraphs stay public-domain German with our own gloss.
7. **A discipline earns its place with a distinct mechanic**, not just new names (D6).
8. **Hidden truth, visible reading.** New hidden state (flaw types, latent doubt, true program soundness) is never shown. The player sees readings, flags and rumors, with sources and reliability.
9. **Performance.** Each new system uses indexes updated per term. Anything per-character (positions on currents, public reputation, knowledge) is computed lazily or kept only for characters who matter: the player, their relationships, candidates, eminent NPCs.

---

## D1 — Currents, public reputation, and the salience gate

**Goal:** a world with weather, and a way for events to reach the people they concern.

### D1.1 Currents

`content/currents.yaml`: id, name, the two poles, a **temperature** (0–100) given as yearly keyframes with interpolation, dated **shocks** (a year and a size), and tags that content can reference. Temperature rises with shocks and with relevant events and acts of characters (a public protest), and falls back toward the keyframe curve.

First set:

| Current | Poles | Keyframes and shocks (illustrative; validate dates) |
|---|---|---|
| Rationalism – Romanticism | Enlightenment and system vs. feeling, nation, nature | The existing character axis; the current is the world's heat. Hot 1800–1830, again around 1890–1910 |
| Liberal – conservative | Constitution, press freedom, student movement vs. throne and altar | Carlsbad Decrees 1819; 1830–33; Göttingen Seven 1837; 1848–49; reaction in the 1850s; "New Era" 1858; the Prussian constitutional conflict 1862–66 |
| The national question | Unity under one state vs. dynastic and Habsburg Germany | 1813–15; 1848; 1866; 1870–71. Kleindeutsch vs. grossdeutsch |
| Confession and state | Confessional church vs. secular state | Hermes condemned 1835; Cologne troubles 1837; Syllabus 1864; Vatican I 1870; the Kulturkampf 1871–78 (D7) |
| The social question | Property and order vs. reform and labor | Pauperism of the 1840s; Verein für Socialpolitik 1872; the Socialist law 1878–90 |
| Science and faith | Naturalism vs. revelation | Strauss 1835; the materialism controversy 1854–55; Darwin 1859, Haeckel 1863–66; Wellhausen 1878 |
| Bildung vs. technology | The humanist Gymnasium vs. the technical and "real" schools | Polytechnic foundations 1825–55; the Technische Hochschulen win doctorates in 1899 |
| Emancipation – antisemitism | Equal rights vs. exclusion | Prussian edict 1812; full emancipation 1869–71; the Berlin dispute 1879–81 |

M5 already holds the content for several of these shocks; link them rather than duplicating them. A women's question current can follow (Zurich 1860s; Prussian universities 1908).

### D1.2 Positions

Each character has a position on each current, −1 to +1. Don't store it for everyone: **derive it on demand** from ideology, conviction, confession, background and traits, and cache it only for characters who matter (the player, relationships, candidates, eminent NPCs). Positions drift with experience and with friends' influence, slowly.

### D1.3 What currents do

- **Events and choices:** events and event options carry `currents: [id, ...]` tags. Hot currents raise the weight of tagged events and decide who gets them (D1.5). Options cost or relieve stress by position (existing M9 mechanism: acting against conviction).
- **Research fodder:** programs, problems and findings in the humanities and social sciences can carry current tags. A hot current makes them more visible and more important (importance multiplier), brings attention and money, and raises the stakes of attacking or supporting them (D3). In natural science, the same applies to a few findings (descent, materialism).
- **Friendship and rivalry:** the distance between two characters' positions, weighted by how hot each current is, enters friendship drift and rivalry formation. Warm friends can survive a gap; hot currents widen it.

### D1.4 Public reputation

A third score, beside prestige and contribution: **how the educated public sees the character**, split by faction.

- Factions: liberal, conservative, Catholic, national, radical. A scalar per faction (−100 to +100), kept for the player and for characters who matter. `Character.public_rep: dict[str, float]` (lazy).
- **Inputs:** taking public stands (signatures, petitions, protests, speeches), writing for the press or giving public lectures (D2), appointments and dismissals, the ledger's public acts, and the current positions of the work you publish.
- **Effects:** patron and ministry favor (a conservative ministry distrusts a loud liberal); invitations; lecture audiences and fees; editors who share a faction (M8); a small modifier in faculty votes; safety or exposure in campaigns (D7); and the character's `Respectability` stays separate (it is standing among peers).
- **Visibility:** the player's own public reputation is shown, roughly (a word and a band). Others': estimates through the M9 knowledge facts.
- Public reputation is **not** prestige. A character can be loved by the public and be unreliable among scholars (Haeckel is the type).

### D1.5 The salience gate

Fix the root cause of prompt fatigue instead of adding more filters one by one.

- Every event and decision computes a **salience** score for the player: closeness of the people involved (own students, grand-students advised, friends, rivals), their own university and discipline, their positions on tagged currents, and the temperature of those currents.
- **Cap:** at most about 3 non-shattering decisions per term reach the player; the rest go into the one-line digest from Phase 0.1 (unless they are shattering events or direct consequences of the player's own choices). Excess decisions carry over to the next term once, then default.
- A player option ("prompt me less / more") scales the cap between 2 and 5.
- **Metric:** report decisions per term (median, 90th percentile) in every balance read.

### D1 done when
`currents.yaml` loads; positions derive and cache; event tags and relevance work; public reputation by faction moves and has effects; the salience cap and digest hold; the Phase 0.1 rule is folded into the gate.

### D1 sim targets
- Median decisions per term ≤ 3; 90th percentile ≤ 5.
- Public reputation varies across characters; a typical eminent character holds clearly signed standings with two or three factions.
- Currents run hot in their historical periods and cool between (check the temperature curves in a read).
- The squeeze metric holds.

---

## D2 — Culture and patrons

**Goal:** cultivation and correspondence open onto a real intellectual world: music, poetry, salons and the great patrons.

### D2.1 Figures

A light class, **not characters**. `content/figures.yaml`: id, name, kind (writer, composer, painter, statesman, patron, salonnière), years, places by date, a taste on the Rationalist–Romantic axis, currents, and a list of **documented episodes** that can become events. Figures don't age or die by the simulation, don't hold chairs and aren't in the lineage. Their dates and places are fixed.

Seed list (verify dates in the content validator):

| Figure | Place and years | What they open |
|---|---|---|
| Goethe | Weimar and Jena, to 1832 | Naturphilosophie and the color-theory quarrel; the Jena circle; Faust epigraphs |
| Kleist | Berlin, to November 1811 | A short window at the 1810 start |
| Hölderlin | The tower in Tübingen, 1807–43 | A visit; the Romantic current; philology |
| Beethoven, Schubert | Vienna, to 1827 and 1828 | Vienna's music; the Vormärz atmosphere |
| Mendelssohn | Berlin and Leipzig; Gewandhaus from 1835; died 1847 | The Bach revival (1829); Jewish-born assimilation; the Mendelssohn family circle |
| Schumann and Clara Schumann | Leipzig, Dresden, Düsseldorf; Schumann died 1856 | The musical press; the Romantic current |
| Brahms | Hamburg, Düsseldorf (1853), Vienna from the 1860s; died 1897 | The Romantic–classical dispute in music; the Vienna circle |
| Wagner | Dresden 1843–49; exile in Zurich 1849–58; Bayreuth 1876; died 1883 | The 1849 uprising; Zurich as refuge; the philologists' Nibelungen |
| Heine | Paris from 1831 | Exile; the emancipation current |
| Wilhelm von Humboldt | Berlin; the university's founder; resigned 1810; died 1835 | The Humboldtian ideal; the early Berlin appointments |
| Alexander von Humboldt | Berlin from 1827; died 1859 | Patronage (D2.4); public lectures; expeditions; the Kosmos |
| Bettina von Arnim, Rahel Varnhagen, Henriette Herz | Berlin | Salons run by women |
| Bismarck, Metternich, Friedrich Wilhelm IV | As statesmen | Currents and campaigns (D7) |

The Faust epigraphs and the ledger tone (01) govern how figures are presented: serious, documented, never played for laughs or hagiography.

### D2.2 Circles

The Cultivate pool gets a **choice of circle** in addition to the existing favor: salon; concert society or Musikverein; a learned society (the Naturforscherversammlung from 1822, the philological associations); a Stammtisch; a student corporation (for the young only); the academy (existing). A circle has a place, a taste, and the figures who frequent it in a given decade. Months spent there raise Charm and Inspiration slowly, raise public reputation with the circle's faction, and **create encounters**.

- **Salons** are largely run by women, which gives women characters (including those outside the universities under M10.5) a real, historically grounded role as hosts, introducers and cultural nodes. A salonnière is an NPC with influence over who meets whom.
- Not every cultivate month needs to find a figure. Most produce friendship and faction effects. Encounters are events.

### D2.3 Encounters

Each encounter is an event built from a documented episode. Choices: how to engage (attend, host, introduce a student, say nothing); outcomes: friendships (with scholars who share the taste), rivalries (with those who don't), Inspiration, public reputation by faction, and **research fodder** (a philologist at the Nibelungenlied, a historian drawn to the Hohenstaufen, a physicist's circle at a Weimar salon). Scholars' work can **feed back into the culture** (philologists' Nibelungen and myth studies are what Wagner used; this raises the public reputation of the scholar with the national and Romantic factions). Don't script too much: a few strong, documented episodes per decade beat many weak ones.

### D2.4 Patrons

Humboldt sponsored an extraordinary number of young scientists. Model **patronage** as a typed relationship, with its own interactions:

- A patron figure (Alexander von Humboldt; later ministers and princes) may take notice of a young character with promise, usually through a letter of introduction, a prize, an exceptional finding or a salon encounter. A patron relationship grows only if kept up (a Correspond or Cultivate cost).
- Effects: introductions (to a ministry, to a foreign scholar), small grants, recommendation weight in appointments, expedition support, and public reputation with the patron's faction.
- **Costs:** a patron's opinions and currents attach to the protégé; losing a patron (death, fall from favor) hurts. Humboldt dies in 1859.
- A player can become a patron themselves later (a lineage with a funded institute), as a higher form of the existing favor.

### D2 done when
Figures load; circles work through the Cultivate pool; at least 20 documented encounters exist across 1810–1900; patronage works as above; salon NPCs exist.

### D2 sim targets
- Encounters fire a few times per played career, not per term; no more than one per two terms.
- Cultivation stays a real tradeoff: months spent in circles must visibly cost research months; the squeeze holds.

---

## D3 — Replication, doubt and refutation

**Goal:** engaging with other people's work becomes a decision under uncertainty with real stakes, and it connects to programs and paradigms.

The M3 replication action (select a finding in the Literature tab) currently gives a success or failure. Replace it with the following. Keep the hidden `soundness` and `importance` of findings and M7's strain on paradigms; build on them.

### D3.1 Flaw types

Every finding generated unsound gets a hidden **flaw type** (kept with its soundness, never shown): `calculation` (an error of logic or arithmetic), `literature` (conflicts with other work or a known technique), `conceptual` (a framing mistake), `artifact` (apparatus, sample or source problem), `fabrication` (rare). Sound findings have none. The flaw type decides who can see the problem (D3.2).

### D3.2 Noticing doubt

Doubt comes from the world, not from a random roll.

- A character notices a problem with a finding when they **read** it (the existing read allocation) or **build on it** (a dependency in their program). They can also be told (a student's report, a friend's letter, rumor).
- **Sensitivity** depends on flaw type: Rigor catches `calculation` and, with Erudition, `artifact`; Erudition catches `literature`; Insight catches `conceptual`. More reading months raise the chance. A low-Rigor, high-Insight character raises many flags and many are wrong (the brilliant paranoid); a high-Rigor, low-Insight one rarely notices anything, but is usually right when they do.
- **Social bias:** work from an opposing school or paradigm gets more scrutiny and a harsher reading; work by friends and by your own school gets less and a more charitable one; hot currents on the finding change both.
- A flag is stored as an M9 knowledge fact: subject, a strength, a source (read, built on, told by someone). **Flags are the "reason to doubt" that gate replication and attack.** NPCs use the same function, sampled only for findings in their own current problem's dependencies and in the field's top-importance list, with a small budget per term.

### D3.3 The reading

Replicating (a Research-pool action, existing cost, plus equipment where it matters) produces a **reading**: the finding's hidden soundness plus noise, plus bias.

- Noise σ depends on the discipline's verb, your Rigor and equipment, and the problem's difficulty. The verbs: *check the proof* (low noise, but a long proof hides errors), *repeat the experiment*, *collate the manuscripts*, *re-survey the site or specimen*, *re-read the sources*. In philosophy there's no replication; there is critique, which is mostly persuasion (D6).
- **Bias terms** (so agreement is not independent evidence): **deference**, pulling the reading toward "supports" in proportion to the author's prestige and your deference; **hostility**, pulling it toward "against" in proportion to how much you dislike the author; **friendship**, a smaller pull toward "supports"; and **paradigm** (D3.9).
- **Display:** a verbal band (strongly supports, leans supports, inconclusive, leans against, strongly against) and a note on how far to trust it ("your apparatus is crude"). Never a number. A high-Inspiration, low-Rigor character's displayed confidence can be too high, with the miscalibration hidden.
- The reading is stored as a knowledge fact (source: own replication). Further replication is possible at the same cost, and sharpens the signal (σ falls) but risks being scooped, since rivals may be checking the same result.
- Students can replicate as an apprenticeship exercise. A student's failed replication of a famous result opens the advising decision in D5.

### D3.4 The decision

After a reading, the player chooses one of the following. An unanswered reading lapses to **Sit** after one term.

| Option | Effects |
|---|---|
| **Sit** | Small Erudition gain; the reading stays a private fact. You stop building on a finding you now doubt (saves wasted months on dependent work). The world's confidence doesn't change. If the finding is important and your reading was clear, your silence is an **omission on the ledger**, scaled by importance and by how many build on it. Later events can punish it ("I had that in my notebook"). |
| **Support** | Publish a confirmation. Raises the finding's visible confidence (so others build on it more); small contribution and prestige (diminishing: the first confirmation counts, the tenth is routine); the author and their friends warm to you; shared embarrassment if it is later refuted, scaled by how strongly you vouched. A **qualified** endorsement hedges both. A rival's endorsement is rare and carries more weight, and can start grudging respect. |
| **Write privately** | A letter to the author (Correspond pool). Gives them the chance to concede, correct, reply or dig in; the relationship effects follow their response. The realistic first move, and the cheap one. |
| **Hand it to someone** | Give the result to a student or ally to publish. They gain credit and you gain cover, but if it comes out you lose standing for the dodge. |
| **Attack** | Publish a refutation. An **intensity** dial: query, correction, full refutation. Resolved as in D3.5. |

### D3.5 Resolving an attack

Two stages.

1. **The immediate social result** depends on persuasion: your reading's strength, Rigor, Charm, standing, allies, extra replications, and **the audience** (D3.9). The audience's belief shifts as a result. This is not decided by truth.
2. **Vindication** is decided by the hidden truth and resolves **later**, as the finding is used and its confidence is revealed (the existing mechanism). Reputations are adjusted retroactively.

Resulting cases:
- **Unsound and you persuade:** large prestige and contribution gain, scaled by the target's standing and by **how much the field has built on the finding** (not only the author's prestige); the author is humiliated; their friends and students turn against you in part; the program takes damage (D3.8).
- **Sound and you persuade:** the finding is wrongly dropped; the field loses; you gain in the short run and your ledger and reputation take the hit when it is rehabilitated.
- **Unsound and you fail to persuade (the Semmelweis case):** you're hurt now; if the finding falls later, you get partial credit for priority.
- **Sound and you fail:** reputation damage with the author's circle and the faction; relationship damage with their friends; stress.
- **Punching down:** attacking a low-standing author with an unused finding gains little and costs you with their patrons.

### D3.6 The author's response

An attacked author (NPC or player) chooses by traits and by what they know: concede; reply publicly (opens a multi-term **Streit**, with friends and schools taking sides); **patch** (adjust the finding: cheap, absorbs the attack, but adds to the program's degeneration score if overused); audit the attacker's own work in turn; mobilize friends and students; appeal to a patron or ministry; or ignore. If the author privately doubts their own result, conceding or doubling down is a ledger event for them.

The same system runs in reverse. NPCs replicate, sit on, support and attack the player's work, with their private readings invisible. Learning about them is through letters, rumor and later revelations ("he had doubted it for years").

### D3.7 NPC policy: refutation is rare

An NPC pursues a public attack only when **several things line up**:

- **Importance:** the finding matters (many dependents, a prominent author, a threat to their own program).
- **A reason to doubt:** a flag from D3.2 above a strength threshold, itself from a dependent anomaly, a contradiction, a student's report, a tip, or a paradigm shift.
- **A clear reading** above a threshold that rises with the author's prestige and the attacker's caution (Forbearance).
- **Exception: grudge plus poor judgment.** Strong hostility lowers the threshold and low Rigor lets weak readings pass it. Hostility also biases the reading itself (D3.3). This is the polemicist, and also the **Oedipal cadet** (D4.3), who has a built-in motive. Ambitious, high-Inspiration characters get a smaller version, since an eminent target is a route to prestige.

The usual outcome of doubt is quieter: a private replication, then sit, a letter, or just not building on it. **Most false results die by neglect.** Public refutation is the tail of the distribution.

**Paradigm shifts are the exception to the rarity:** when a challenger reinterprets old findings, many results become suspect at once and attacks cluster (the wave described in D3.8).

### D3.8 Programs and paradigms

Attacks are attacks on programs. Extend M6/M7; reuse M7's hidden strain.

- **Core and periphery.** Each program's findings are tagged **core** (what it stands on) or **peripheral** (its protective belt). A refuted peripheral finding is absorbed and the program adjusts. A refuted core finding damages everything depending on it. The attacker's payoff and the program's defensive reaction both scale with the damage. The defense scales with the program's **cohesion** and size (members and dependent findings): you fight a school, not only a person.
- **Anomalies.** Every flag, failed replication or public attack adds to the program's anomaly count; set against its **progress rate** (new findings that hold up), this gives a degenerating or progressive program. A paradigm in crisis is a set of degenerating programs. Feed this into M7's strain rather than replacing it. A program built on an unsound core produces anomalies slowly, through use, so crises arise from the truth itself as well as from scripted triggers.
- **Latent doubt and cascades.** Each program has a hidden reservoir of **latent doubt**: the sum of what members and outsiders noticed and sat on. Speaking out is costly for juniors and against dominant programs. A **trigger** lowers the cost: a high-status defector, a rival program's visible success, the founder's death or retirement. Then the reservoir releases: a wave of attacks, supports turned into retractions, "everyone had suspected it" events.
- **Refutation needs a replacement.** An attack on a core finding is much more persuasive, and pays more, if you attach an **alternative program** of your own. Without one it mostly leaves a vacuum (little prestige, a fragile win). With one it opens a **paradigm contest**, the highest-stakes move in the game: founder of the winner if you're right, discredited challenger if not.
- **Lineage dominance.** Large dominant schools are protected by cohesion, and they build latent doubt. A rising school with a real alternative and a strong young cohort can topple one. This is an endogenous check on dominance (replace any hand-tuned caps).

### D3.9 Paradigm-relative reading and audiences (do after the rest of D3 is stable)

- The same result is support in one paradigm and an anomaly in another, so the reading band depends on the **replicator's paradigm relative to the finding**. A failed replication across paradigms is more easily blamed on the replicator's skill (tacit knowledge), so a cross-paradigm attack is less persuasive to incumbents.
- **Persuasion is computed per audience:** incumbent school, the undecided and young, patrons and ministry, the public (by faction, D1.4). Incumbents rarely convert; the shift runs through students and appointments (so through succession and D4). This is Planck's remark about funerals as mechanism.

### D3.10 Self-audit

The noticing function (D3.2) also applies to **your own work before you publish**. A high-Rigor character catches their own error. A high-Insight, low-Rigor one can publish a mistake, and discovering it later is a stress and ledger event. The mechanism works on the player instead of only on others.

### D3 done when
Flaw types exist; noticing and flags work for the player and NPCs; replication gives a reading band with bias terms; the five options work with their effects; attacks resolve in two stages; authors respond; NPC refutation follows D3.7; core/periphery, anomalies, latent doubt and cascades and attack-with-alternative work for programs. D3.9 and D3.10 can follow.

### D3 sim targets
- **Public refutations:** about 0–3 per discipline per decade; one or two memorable Streits per generation; most doubt ends in sit or a quiet letter. A refutation wave during a paradigm shift.
- The share of public attacks driven by grudge plus low Rigor is a minority (about a third at most); if higher, thresholds are too low.
- Over a career, a policy that never attacks gains little but is safe; a `polemicist` policy (new) that attacks on weak readings loses on average. `career_arc` should support when strong, sit when weak and never attack. Add policies for these.
- Support does not become free prestige: diminishing returns visible in a read.
- Sitting on important results shows on the ledger.
- Headless time within 1.2× (NPC noticing is sparse and budgeted).
- Determinism tests; tests that no attack fires without a flag above threshold; tests that sound findings produce consistent reading distributions.

---

## D4 — Schools: genealogy, cadets and extinction

**Goal:** lineages become living schools with internal politics: they branch, quarrel and die. This also shrinks the set of people any character has a stake in.

### D4.1 Two notions

- **Genealogy** is the permanent tree of who advised whom. It never changes, and feeds the Reckoning, the ledger and the end-of-game tally. A great founder's descendants may be huge (Gauss's were), and that must stay visible.
- **School** is a live political unit: a group with a shared program and cohesion, with members, a head and mutual interest. Schools split, quarrel and die. **Balance targets use genealogy; interest and prompts use schools.**

A school has an id, a founder, a head, members, its programs, a cohesion score, and a name when large (the M10 NPC school naming extends to this).

### D4.2 Cadet schools

A student who leaves low in affinity and starts their own students (or holds a chair that attracts them) **founds a cadet school** instead of staying in the parent school. Most low-affinity students found nothing and drift. Cadet founding is a deliberate outcome, with conditions: low affinity (relationship, program distance, ideology and paradigm), plus students or a chair. States:

| State | Description |
|---|---|
| Loyal | Stays in the parent school |
| Cordial cadet | Own school, friendly terms with the parent |
| Hostile cadet | Own school, in opposition |
| Apostate | Public renunciation, with its own event |

The state follows the relationship history and traits. High Inspiration, low deference and accumulated resentment make the Oedipal case; D5's advising conflicts feed it.

Paradigms cause splits as well: when a paradigm shifts, a school divides by who converts (the Hegelian Right and Left; Gauss's school fragmenting across Göttingen and Berlin). Cohesion falls with size and with generational distance from the founder, so large schools branch naturally.

### D4.3 The Oedipal cadet

The hostile cadet is the natural source of **hatred-driven attacks on the parent program's core** (D3.7): a built-in motive and a biased reading. The master's responses are institutional verbs: withhold recommendations, fight for the students, patch, appeal, or reconcile. A late **reconciliation** (a deathbed, an obituary) gives the arc an ending.

### D4.4 Dormancy, extinction, revival

A school is **dormant** when no living member holds a post or has active students, and **extinct** after a number of years (about 15) with no new doctoral descendants. The genealogy entry stays. Optional: a later scholar can **revive** an extinct school's program by archival rediscovery (the Mendel pattern), which rewards keeping a founder's work alive. With about one doctoral descendant per member, most lines should die and a few grow very large. After M10 (most doctors leaving academia) extinction should be common.

If the player's heir line dies out, an optional rule lets play continue as a cadet founder. Treat as a choice for the designer, off by default.

### D4.5 Interest

Replace "same lineage" with **interest**: relationship strength and school membership, decaying with generational distance. A direct student matters a lot; a grand-student less; beyond that only through a relationship you formed. A cadet who split keeps a direct tie as student, rival or friend, so the existing friendship and rivalry thresholds still apply. Maintain school membership **incrementally**; the stake test is a set lookup.

### D4 done when
Genealogy and school are separate; cadet founding, states, extinction and revival work; interest uses decay; the stake test and prompts use schools.

### D4 sim targets
- Genealogy dominance unchanged by the split; school sizes are heavy-tailed with many extinctions.
- Prompts per term fall further (compare with D1).
- Cadet founders appear in a modest share of eminent schools (a read decides; start at about a fifth to a third of schools of 10+ members producing one within two generations).
- Genealogy tree invariants: no node lost in a split; descendants counts unchanged.

---

## D5 — Advising, interactions, friendship and rivalry, expeditions

**Goal:** more life in the central relationships, cheaper ways to keep them up, and more rewarding and more dangerous travel.

### D5.1 Advising events from the pair

Generate advising conflicts from the **dyad**: where student and advisor differ in method, politics, aesthetics, religion or money. Events then explain themselves. Don't roll; check conditions.

| Family | Examples |
|---|---|
| Life | A marriage request (a Privatdozent had no salary; lecture fees), a student falling for your daughter (son-in-law succession was real; Dirichlet married a Mendelssohn), a family recall to the business or the pulpit, a conversion for career |
| Politics | A student arrested in the Demagogue persecutions: shield him (a risk, a ledger entry) or let him go; a student's protest; a student who disagrees with your stand |
| Method and credit | A speculative vs. rigorous dispute; a student's finding you suspect is unsound (publish, hold, suppress); a priority dispute with you; a poaching offer from a rival |
| Crisis | An intellectual breakdown (Cantor); money trouble that you can cover from your own stored time; a crisis of faith; an episode (M9) |
| Later | The student who outgrows you: the relationship type shifts to peer, with resentment possible |

- Advising **styles** (hands-off, micromanaging, patron, exploiter of student labor) interact with student traits.
- Every choice shows its stress price (M9). Support in crisis is **months from the Advise pool** or money (stored time).
- A student's failed replication of a famous result (D3.3) opens a decision: shield, encourage or discourage the student from going public; credit; the risk of the famous author's circle.
- Feed D4: repeated bad outcomes raise cadet and Oedipal odds.

### D5.2 Interaction tiers

Interactions in `content/interactions.yaml` currently cost 0.25–2 months and some have effects that look small for the price. Restructure into three tiers. **First check** how the allocation denominates months: if the minimum cost is 0.25, add finer units (0.1) or per-pool "ticks"; do not leave touches at a full quarter-month.

| Tier | Examples | Cost | Effect |
|---|---|---|---|
| **Touch** | A letter; "what do you want?"; a note of thanks | about 0.1 | Small but reliable: holds off relationship decay; reveals a knowledge fact (an ambition, a worry, a current problem) |
| **Engage** | Dinner; reading a draft; a walk; mentoring a student for a week; an introduction | 0.25–0.5 | Moderate friendship, affinity, estimate-sharpening; raises later visit outcomes |
| **Invest** | A visit; a full term of close mentoring; traveling together; hosting | 1–2 | Large effect, plus a chance to start an **event chain** |

- **Relationship maintenance:** friendships and alliances decay without contact. Cheap contact is necessary, and its returns **diminish** for the same person within a term, so touch-everyone is not optimal and the squeeze holds.
- **Event chains:** a visit or a close mentoring period can trigger a multi-step chain (a friend in trouble, a shared discovery, an invitation, a quarrel). Chains give a wider spread of outcomes than the current single follow-up.
- Keep the existing twelve (M9) and add: **ask your student what they want** (Touch, Advise), **a gift or a loan** (money, stored time), **host a seminar evening** (Engage, Cultivate), **write to the author about a result** (D3.4).

### D5.3 More friendship and rivalry events

Generate from relationship state, not from random tables. Relationships can **transform**: friends can become rivals, rivals can become friends. Wöhler and Liebig were friends who collaborated and competed.

- **Friendship:** shared travel; co-authorship; support in crisis; a friend's heresy trial; a loan; a friend moving to your rival's school; an introduction that pays off; a friend's student who needs placing; a friend's death and who writes the obituary.
- **Rivalry:** a priority dispute; sniping in reviews; competing for a chair; poaching a student; a public polemic; a rival's illness (do you visit?); a rival's misfortune you could exploit; a grudging respect after a rival's endorsement (D3.4); a duel of honor, in the youth years only.
- Fire these through the D1.5 salience gate. Both parties' positions on hot currents (D1.3) and the school structure (D4) make the content.

### D5.4 Expeditions: riskier and richer

M11's fieldwork (archive trips, digs, expeditions, observation stations) stays; rework the **expedition and dig** kinds to a higher mean **and** higher variance.

- **Risks:** robbery, disease, arrest or obstruction by authorities (Ottoman, Russian, reactionary), shipwreck, a fatal accident, political trouble at home during the absence (1848). Death must be possible (Leichhardt vanished in 1848).
- **Rewards:** serendipitous finds that seed new problems (including in natural history, D6); a burst of Inspiration; patrons (D2.4); friendships and local collaborators; collections that become assets.
- **Costs while away:** students unadvised, the chair covered, correspondence slow (existing). Absence is the cost that holds the squeeze.
- **Event chains** (D5.2) replace single events en route; the outcomes at return depend on how the chain went.
- **Students along:** larger affinity gains, training and real risk. A student's death on an expedition is a ledger entry and a stress source.

### D5 done when
Dyad-driven advising events and styles work; tiers and decay work; the new interactions exist; friendship and rivalry events fire from state and relationships transform; expeditions have the new risks and rewards.

### D5 sim targets
- Touch actions are used often, Invest actions rarely, with no dominant strategy of touching everyone.
- Advising events fire a few times per student career, not per term.
- Expeditions: a wider spread of outcomes; deaths on expeditions a few percent; an average positive return for characters with the right traits and a negative one for others.
- Squeeze metric holds.

---

## D6 — New disciplines

**Goal:** the intellectual world is complete enough that great German scholars like Humboldt, Hegel, Schopenhauer and Strauss have somewhere to work, and each new field plays differently.

**Rule 7:** each discipline needs a **distinct mechanic**, in addition to `stat_weights`, adjacency by year, at least four programs, paradigm challengers where history gives them, and dated problems. (M11 already added history, physiology, physical chemistry and psychology, with emergence and the validator. Check whether medicine exists as a discipline; if physiology emerges from "medicine and physics" per 10, medicine should too. If not, add it here.)

### D6.1 The disciplines

| Discipline | Present from | Distinct mechanic | Link to currents |
|---|---|---|---|
| **Natural history** (botany, zoology, geology; later biology) | 1810 | **Collections** are assets (specimens and museum posts) and keep evidence, so replication means re-examining specimens; expeditions are the main research action (D5.4); priority in naming | Science and faith; the national current (the Naturforscherversammlung) |
| **Philosophy** | 1810 | **Systems and reception cycles** (D6.3): schools rise by charisma and chair control, split, and fade or return | Rationalism–Romanticism; science and faith; liberal–conservative |
| **History, archaeology, textual criticism** (extends M11 history) | 1810 | **Archives and sources**; source criticism; excavation as fieldwork; biblical criticism | Confession and state; science and faith; the national question |
| **Political economy and statistics** (Staatswissenschaften) | 1810 | **Policy influence**: ministerial commissions and advisory posts; findings are policy-relevant and so heavily contested | Social question; liberal–conservative |
| **Engineering** (Technische Hochschulen) | 1825 | **A status gap**: Technische Hochschulen have money, equipment and industry ties, but lower Respectability and no doctorate until 1899; graduates go to industry; patents | Bildung vs. technology |
| **Law** (optional, later in D6) | 1810 | **Codification politics**; the civil-service pipeline; the Historical vs. codifiers fight | Liberal–conservative; national |
| **Theology** (Protestant and Catholic; optional, needed for D7) | 1810 | **The church's veto**: appointments need confessional approval; oaths and censure; high criticism | Confession and state; science and faith |

Add disciplines one at a time and run a read after each. Suggested order: natural history, history and criticism, philosophy, political economy, engineering, then law and theology (the latter needed before D7's Kulturkampf content).

### D6.2 Natural history details

- **Collections:** a university or museum collection is a stored-time asset (built through months, expeditions and gifts, lost to fire, war or neglect). It raises a program's progress and gates problems that need specimens. A **museum post** is a career (extends M10.4: keeper of a collection).
- **Patronage:** Humboldt as patron (D2.4) is most useful here.
- **Religious conflict:** the creation vs. transmutation fight, the materialism controversy of 1854–55, Darwin from 1859. Characters with strong confessional or ideological positions take sides; cadets and Streits (D3, D4) are common here.
- **Replication verb:** re-examine the type specimen; re-survey the site.

### D6.3 Philosophy details: reception cycles

Soundness does not resolve by experiment. Give each philosophical **system** (a finding of kind `system`) a **durability** that depends on:
- its fit with the currents of the moment (a system that speaks to a hot current spreads);
- chair control: how many chairs its school holds and the ministry's favor (Hegel as the Prussian state's philosopher; Schelling called to Berlin in 1841 to counter the Hegelians: a ministry imposing a philosopher is an event);
- the quality of its disciples;
- a hidden internal coherence value, which matters less in the short run than the first three but dominates in the long run.

Systems rise and fall in **reception cycles**: a system can fade and return (Kant's return in the 1860s). Splits (Hegel's Right and Left after 1831) happen at cohesion thresholds (D4). "Replicating" a system is a **critique** in print; attacks work by persuasion with the audience model (D3.9). Schopenhauer's lecturing against Hegel to empty rooms is the model of a system out of favor.

### D6.4 Other disciplines in brief

- **History and criticism:** archives (existing corpus-access multipliers), excavations (Troy 1870s, Olympia 1875–81, Pergamon from 1878), textual method (Lachmann), biblical criticism as the main religious-conflict generator (Strauss 1835, the Tübingen school, Wellhausen 1878, who resigned his chair over conscience).
- **Political economy:** commissions and advisory posts (the Zollverein 1834, the Prussian statistical bureau, the Verein für Socialpolitik 1872); the Historical School vs. the marginalists in the Methodenstreit of 1883.
- **Engineering:** a status gap that closes in 1899; patents (extend M10's chemistry contracts: money against publication delay); an applied-math alliance (Göttingen from the 1890s).
- **Law:** the Savigny–Thibaut dispute (1814); the German civil code (adopted 1896, in force 1900). Large faculties; law is the route into the civil service.
- **Theology:** the bishop's approval for Catholic chairs; Hermes (condemned 1835); Döllinger and the Old Catholics (1871).

### D6.5 Seed content (verify dates with the content validator)

Each bullet is a candidate program and its dated problems. Authors: check every date against `python -m doktorvater.tools.content` for anachronisms (the diamagnetism lesson).

**Natural history**
- *Plant geography and the physical world:* isotherms (1817); altitude zonation; the terrestrial magnetism network (the Göttingen Magnetic Union, 1834, with the physicists); the Kosmos synthesis (1845–62).
- *Comparative anatomy and embryology:* homology; correlation of parts; germ layers and the mammalian egg (von Baer 1827–28); recapitulation.
- *Systematics and morphology:* the natural vs. the artificial system; the archetype (Goethe's metamorphosis of plants, 1790); Naturphilosophie typology (Oken); phylogenetic trees (Haeckel 1866).
- *Geology and palaeontology:* Neptunism vs. Vulcanism; catastrophism vs. uniformitarianism (Lyell 1830–33); the glacial theory (Agassiz 1837); Jurassic stratigraphy.
- *Cell and development:* cell theory (1838–39); "every cell from a cell" (1855). Overlaps physiology.
- *Descent and heredity:* transmutation; Darwin 1859; Haeckel from 1863; germ plasm in the 1880s; Mendel (1866) and his rediscovery (1900).
- Paradigm challengers (M7 style): uniformitarianism (1830s), cell theory (1838), descent with modification (1859).

**Philosophy**
- *Systems of idealism:* Fichte (to 1814), Schelling, Hegel (Berlin 1818–31).
- *Critical philosophy and psychology:* Herbart (Königsberg to 1833, Göttingen 1833–41); Lotze at Göttingen (1844–81).
- *Pessimism and the will:* Schopenhauer (1818–19).
- *Left Hegelian critique:* Strauss (1835), Feuerbach (1841).
- *Logic and foundations:* Bolzano (1837), Trendelenburg (1840), Frege (1879, Jena).
- *Neo-Kantianism:* Liebmann (1865), Lange (1866), Cohen at Marburg (from 1876).
- *Materialism:* the controversy of 1854–55; Büchner.

**History and criticism**
- *Textual method:* Lachmann's editions (1826 Nibelungen; 1831 New Testament).
- *Biblical criticism:* Strauss (1835); the Tübingen school; Wellhausen (1878).
- *Egyptology and Near East:* Lepsius's expedition (1842–45); cuneiform decipherment.
- *Excavation:* Troy (1870s); Olympia (1875–81); Pergamon (from 1878).
- *The historical school:* Ranke's seminar (1830s); Mommsen.

**Political economy**
- *Cameralism to classical economy*; *the National System* (List, 1841); *the Historical School* (Roscher 1843, Knies, Hildebrand); *statistics* (the Prussian bureau); *marginalism* (Menger 1871); *socialism of the chair* (1872); *the Methodenstreit* (1883).

**Engineering**
- *Machine design and kinematics* (Redtenbacher, Karlsruhe; Reuleaux 1875); *graphic statics* (Culmann, Zurich 1866); *thermodynamics of engines*; *electrical engineering* (the first chair, Darmstadt 1882); *chemical engineering and refrigeration* (Linde); *aerodynamics* (Göttingen, 1900s).

**Law and theology** (lower priority): the Historical School and codification; the Catholic Tübingen school; Hermesianism.

### D6 done when
Natural history, history and criticism, philosophy, political economy and engineering exist with at least four programs each, their mechanics, dated problems and challengers; the validator passes; each has a bookmark or a place in the Universities tab chairs. Law and theology follow.

### D6 sim targets
- Each discipline holds a plausible share of chairs; none empties out; dominance does not return (genealogy vs. school).
- Each mechanic is used: collections built, systems rising and falling, policy commissions held.
- Headless time within 1.3× per added discipline pair (check content volume).

---

## D7 — Campaigns and the German-speaking world

**Goal:** period events become **campaigns** that put pressure on groups over years, and the map widens to the rest of the German cultural sphere.

### D7.1 Campaigns

`content/campaigns.yaml`: id, name, years, polity scope, trigger, phases (each a range of years with its rules), the **currents** it heats, the **groups** it targets (confession, ideology, party, origin), the **rules it applies** (oaths, dismissal powers, appointment preferences, censorship, exam requirements), **player decisions** at institutional level only, **exits** (move to another polity; Switzerland as refuge), and **ledger consequences**.

- Each year, characters in scope have an **exposure** score (position on the relevant current, group membership, public reputation with the targeted faction, visible acts). Exposure turns into events: a warning, an investigation, a dismissal, a call to take an oath, an offer to leave.
- Player verbs are institutional: sign, refuse, petition, shelter a colleague or student, testify, resign, move. Never generate abusive text. Targeted characters keep their own agency and research (01, tone).
- **Everyone is touched.** Characters not targeted face choices too: sign the petition, shelter a friend, remain silent (a ledger omission).

### D7.2 Campaign list

| Campaign | Years | Notes |
|---|---|---|
| Demagogue persecution | 1819–late 1820s | The Carlsbad Decrees (1819); the Mainz commission; De Wette dismissed in 1819 and to Basel in 1822; Arndt; Jahn; Fries at Jena; Bolzano at Prague |
| Vormärz censorship and Young Germany | 1830s–40s | The 1835 ban; the Göttingen Seven (1837; already in M5) |
| The Hermes and Cologne affairs | 1835–37 | Catholic theology and the state |
| Reaction after 1848 | 1850s | Dismissals of 1848ers (Mommsen at Leipzig, 1851); the conservative purge of faculties |
| The Konfliktzeit | 1862–66 | The army budget; academic split between the Progressives and the government |
| **The Kulturkampf** | 1871–78 acute; to 1887 | See D7.3 |
| The Socialist law | 1878–90 | Exposure for social-democratic and "socialist of the chair" scholars; later disciplinary law for Privatdozenten (the Arons law, 1898) |
| The Berlin antisemitism dispute | 1879–81 | Already in M5; link as a campaign |

### D7.3 The Kulturkampf

M5 has a single Kulturkampf event; replace it with a campaign.

- **Phases (illustrative):** 1871 (the Catholic section of the ministry abolished; Döllinger excommunicated; the Old Catholic movement; the pulpit paragraph); 1872 (school supervision law; the Jesuit ban); 1873–75 (the May Laws: state control of clerical training and exams; civil marriage; bishops imprisoned); 1878 (Leo XIII; softening begins); 1880–87 (the "peace laws").
- **Who is touched:** Catholic theologians and Catholic scholars generally; faculties with Catholic chairs (Bonn, Breslau, Münster, Braunsberg, and in Bavaria Munich and Würzburg); scholars with ties to the Center party; and their friends and students.
- **Options for a Catholic character:** accept the state's terms (a career at the cost of standing with the church and the Catholic faction); refuse infallibility and join the Old Catholics (keep the post, lose the church); refuse the state (lose the chair); **move** to Bavaria, Austria or Switzerland (exit); or keep quiet. Each has its stress price (M9) and public-reputation effects by faction.
- **Standing pressure:** Parität: Catholics are underrepresented in Prussian chairs, so appointments carry a confessional bias against them throughout (a content rule, adjustable). Counter-institutions appear: the Görres Society (1876); later the Catholic university at Fribourg (1889).
- **For everyone else:** petitions; whether to shelter or lobby for a Catholic friend or student; which side your university's faculty takes; Protestant and liberal scholars' own position on the state's measures.

### D7.4 The German-speaking world

Extend `world.yaml` with new polities and universities. Each gets its own **rule set**: how appointments are made (faculty list, ministry, or a mix), confession requirements, language, censorship, funding, and refuge or exclusion function. Cross-border calls are gated by confession, language and the cost of moving.

| Place | What's different |
|---|---|
| **Zurich** (University 1833; Polytechnic 1855) | Founded by liberal Radicals, who stocked it with German refugees and Naturphilosophen (Oken was its first rector). Hires foreigners because it must; a refuge (Mommsen 1852; Wagner in exile). Admits women to doctorates from the 1860s: the existing "abroad: Zurich" career for women |
| **Basel** (University 1460) | A small old university with a Bernoulli and Euler heritage; refuge for De Wette (1822); Burckhardt; Nietzsche from 1869 |
| **Vienna** | Before 1848 a state-run teaching institution under Metternich's censorship; after the Thun-Hohenstein reforms (1849) it adopts the Humboldtian model and rises (medicine; Boltzmann, Mach, Brentano). Ministry appointments; Catholic and Habsburg constraints |
| **Prague** | Bolzano early (dismissed 1819); the university splits into German and Czech universities in 1882, which makes national conflict a mechanic |
| **Budapest** | Hungarian becomes the language of instruction (law of 1844); the 1848 revolution; Jewish assimilation; a distinct state relationship |

Candidates for later (not now): Dorpat (Baltic-German, in the Russian Empire, Russification from the 1890s), Graz, Innsbruck, Czernowitz (1875), Bern.

- **Refuge:** a character dismissed or threatened by a campaign gets a **move to Switzerland** option (or Austria, for Catholics) with its own costs: loss of Prussian standing, language and funding differences, a lower salary, and a new network.
- **Performance:** the new universities are small and mostly background tier (M10 note); promote to full simulation when the player interacts.
- Check which of Jena, Königsberg, Munich and Bonn exist after M10 (the progress notes say fifteen universities; Jena, Königsberg and Munich are in the planned list).

### D7 done when
The campaign type loads and runs; the eight campaigns exist, with the Kulturkampf replaced by a full campaign; the five new places exist with their rule sets; refuge moves work; Catholic characters face the new challenges.

### D7 sim targets
- Campaigns touch a minority of characters in scope each year; Catholic characters in Prussia during 1871–78 face a visible but not universal effect.
- Dismissals and refuge moves occur at historically plausible rates (a handful per decade in scope; a few to Switzerland per decade in the 1830s–50s).
- Squeeze metric holds; headless time within 1.3×.

---

## Tests, reads and process for every stage

- Determinism tests continue to pass; new RNG draws go through the one seeded RNG. Add tests for the invariants named in each stage (no attack without a flag; genealogy intact after a split; salience cap; extinction conditions).
- After each stage, add a balance read to `09_open_questions.md` (as for M9–M11) with: decisions per term, squeeze metric, founder and played-character publications, dominance by genealogy and school, headless time, and the stage's targets above.
- Update `docs/progress.md` when a stage is done.
- Where a stage conflicts with an earlier decision in 09, choose the simplest option, keep it easy to change, and note it in 09.
- Add new policies to the simulator as named above (`polemicist`; replication behavior for `career_arc`).
