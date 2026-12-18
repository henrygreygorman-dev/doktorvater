# 01 — Vision

## Pitch

A Crusader Kings–style dynastic simulator for academic dynasties. You begin in the 1810s with a mathematician-physicist at Göttingen (or a lightly fictionalized equivalent) and try to build a lineage of students, students' students and research programs that survives a century of revolutions, reforms, paradigm shifts, emigration and two world wars.

The founder is a math-physics generalist on purpose. Over a few generations the lineage can branch naturally into any of the sciences as they take shape, or into philosophy and the humanities through marriage-like co-advising with a philologist down the hall, or through a son who is hopeless at analysis and superb at Sanskrit.

## Why it should be fun

Crusader Kings works because your heirs are disappointing people with agendas of their own. Academia delivers that for free:

- Your most brilliant student defects to a rival school.
- Your loyal student is a mediocrity who will inherit the chair anyway.
- You co-advise your best student with a physical chemist to get access to his apparatus.
- A feud over notation poisons two lineages for sixty years.
- 1933 arrives and the dynasty you spent hours building is scattered to Princeton and Istanbul, or stays and makes choices you have to live with.

The systems should generate these stories on their own, without relying on authored content that runs out.

## Design pillars

1. **Every advantage has a cost.** No stat, background, location or choice is strictly better. Experimental labs bring money and stability and lock you in. Commercial money pleases ministers and embarrasses you in front of the faculty. The prodigy is brilliant and fragile.
2. **What mattered is not what was celebrated.** Prestige (spendable now) and contribution (what posterity decides mattered) are tracked separately, and the gap between them is the drama.
3. **History pushes; outcomes can diverge.** Real events arrive roughly on schedule, but outcomes are not guaranteed, so the player's hindsight isn't a cheat code. 1848 can go differently in different cities.
4. **Many ways to be great.** Insight is not the only road. Sitzfleisch, Rigor, Forbearance, Inspiration and Erudition all produce real contribution: editions, catalogues, instruments, textbooks, institutes, and the students who carry a school.
5. **Legible failure.** When things go wrong the player should think "I misjudged her," not "the dice hated me." Hidden information yes; arbitrary outcomes no. Show noisy signals and let players learn to read them.
6. **People have wills.** Students and colleagues pursue their own goals. The best student may be right to leave.

## The experience: three registers

The player should move between three states, and each makes the others land.

1. **Awe.** "We are moving the frontiers of knowledge forward and taking part in a great chapter of human history."
2. **The forest lost for the trees.** Academic politics, fundraising, appointments, professional survival.
3. **The world shattering.** Real events intrude, spectacularly and horribly: a promising student shot on the barricades in 1848; French and German colleagues becoming enemies in 1870–71; your chemistry used to kill thousands at the front in 1915; and much worse in the Second World War and after.

The awe makes the politics feel petty, and the awe and the politics together are what make the shattering hurt.

### Rhythm
- **The middle register is the default.** It's most of an academic life, and it makes the other two land.
- **Awe comes in bursts** tied to real moments: a finding that completes a program, a paradigm turning, a student surpassing you.
- **Shattering is rare and must never feel like a scheduled difficulty spike.** Many terms of routine, then everything changes in one.

### Making awe concrete
"Importance +12" won't make anyone feel they're in the history of human knowledge. Tools:
- A short, well-written line saying what was actually understood ("For the first time, someone can say why the needle moves").
- A map of knowledge that visibly fills in.
- Contemporaries writing to you about it.
- Occasionally seeing a finding become something in the world: a telegraph line, a dye works, a vaccine.
- **It should feel collective.** You are one hand among many; a program completing should feel bigger than your character.

### Losing the forest for the trees
This should be something the player *does*, not something they watch. The ideal moment is when the player realizes they've spent ten terms optimizing a chair appointment and haven't looked at the research in years. Support it quietly:
- The game doesn't announce when a program starts degenerating.
- The reminder of what it was all for comes from inside the fiction: a student asking why they got into this, an old friend's letter.

### Staging the shattering
- **It only works through attachment.** These events should, where possible, land on people the player has invested in: the student they chose, advised and had hopes for.
- **Stage them differently from ordinary events:** no options, a distinct visual treatment, auto-advance stops, time stops.
- **Then the aftermath is ordinary game mechanics again:** an empty slot in the lab, a chair someone wants, a grieving advisor with reduced Sitzfleisch. The return to routine is part of the horror.

## Moral choices and consequences

The player can make morally questionable or outright evil choices. The game is unflinching about the consequences **even when the player character gets away with it.** A Von Braun–type career must be possible: the V-2 killed more of the prisoners forced to build it at Mittelbau-Dora than people it struck as a weapon, and its chief engineer was brought to America under Operation Paperclip and helped put men on the Moon. The game should let you do that, be rewarded for it within its own systems, and never let the record forget.

Principles:
- **The rewards are real.** If evil choices are always secretly bad strategy, the game is lying, and moralizing. Sometimes the vacated chair really does make your career.
- **Posterity sees everything.** Prestige and contribution stay separate, and the record keeps a third column: what it cost and who paid (see "The ledger" in 05). Your character may die honored; the end screen shows the names of the people in the tunnels.
- **Victims are specific.** Not "thousands died" alone, but people the game knows, ideally some the player met: a former collaborator, a student turned away, a rival's family.
- **Students inherit it.** Some keep quiet, some leave, some spend their careers on what you did. The lineage carries the choice.
- **No relish. Institutional verbs only:** accepting a contract, signing a requisition, attending a meeting, recommending someone, staying silent. The game never asks the player to perform cruelty directly or presents it as fun. That restraint is what makes it horrifying, and it's historically accurate: most participants did their part through paperwork.
- **No moral commentary.** The game shows; it doesn't lecture. No score for evil.
- **Looking away is a choice.** The player may skip an aftermath screen; the game can record that they chose not to look.

### The cost scales with understanding
Some catastrophes, the Manhattan Project above all, should first feel exciting and generative: the best colleagues, unlimited money, problems solved in weeks, Inspiration multipliers at full strength, a huge prestige boost. Then the bill arrives in a single term.

The psychological cost depends on the character: a combination of Insight, Breadth and conscience, so the people who best grasp what they've made are hit hardest, while a narrow, incurious one can come out almost untouched. The reckoning takes different shapes (leaving, petitioning, later activism, doubling down, being broken, being destroyed by the state they served); see 06 and 07.

## Setting and scope

- **Start:** c. 1810–1820, Göttingen, Kingdom of Hanover.
- **Full game end:** the mid-1960s (decided). The MVP ends in 1914; M12 extends it to 1933 (see 10 and 11).
- **Geography:** German states at the center; Britain, France, the Habsburg lands, America, Russia, Italy, Spain and others as destinations with distinct tradeoffs.
- **Disciplines:** emerge over time. At the start, "natural philosophy," "mathematics," "philology" and "philosophy" are broad; physics, chemistry, physiology, physical chemistry and so on split off as programs mature.

## Tone and the darker history

The game takes place in a world of systematic exclusion (of Jews, women, Catholics in some places, colonial subjects) and ends in fascism and war. That has to be in the game, because it shaped who could become a scholar and where lineages went. Guidelines:

- **Real costs, honestly modeled.** Admitting the tailor's daughter from Budapest costs funding, political capital and placement difficulty, because it did. The game should not smooth that over. It should also make the reward real: talent others won't take is talent you get cheaply.
- **Institutional verbs only.** Players act through petitions, appointments, recommendations, endorsements, signatures and silences. The game never asks the player to compose abuse, and never generates it as flavor text.
- **Targeted characters are people.** They have their own stats, goals, research and agency. They are never merely a consequence of someone else's morality choice.
- **Bigotry limits perception.** An antisemitic character doesn't see a Jewish student's Insight accurately. The player may know she's brilliant and watch their character dismiss her.
- **Fascism and Stalinism are not one more faction with tidy bonuses.** They can offer real short-term gains, including vacated chairs, and the game shows whose chairs they were. The bill comes in collaboration, talent, reputation and the final reckoning. The player can still choose them; see "Moral choices and consequences" above.
- **Mental illness is not the price of genius.** It is a vulnerability, often hidden, triggered by stress. Episodes are never treated as loot. The interesting choices mostly belong to the people around the person.
