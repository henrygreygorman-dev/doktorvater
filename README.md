# Doktorvater

*A dynastic simulation of academic lineages, 1810–1914.*

Think *Crusader Kings*, except the dynasty is a chain of advisors and students, the realm is a research program, and the wars are priority disputes, paradigm shifts, and the actual wars that come for the department anyway.

You play one scholar at a time, starting with a mathematician at Göttingen in 1810. You split their limited working life among research, teaching, advising and politics, choose which students to take on, and decide what to publish. When your scholar retires or dies, you carry on as one of their students. The game ends in 1914, or earlier if your lineage dies out.

> **Status:** an early, playable prototype that runs in your browser (or in a terminal). Expect rough balance. See [docs/progress.md](docs/progress.md) for what's built.
>
> **Play online:** https://henrygreygorman-dev.github.io/doktorvater/ (nothing to install; the first load takes a few seconds).

## Install and run

You need [uv](https://docs.astral.sh/uv/), which installs the right Python (3.12) by itself, and [git](https://git-scm.com/).

1. **Install uv** (once):

   ```powershell
   # Windows (PowerShell)
   powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
   ```

   ```sh
   # macOS / Linux
   curl -LsSf https://astral.sh/uv/install.sh | sh
   ```

   Open a new terminal afterwards so `uv` is on your PATH.

2. **Get the game and its dependencies:**

   ```sh
   git clone <this repository's URL> doktorvater
   cd doktorvater
   uv sync
   ```

3. **Play in your browser:**

   ```sh
   uv run python -m doktorvater.web
   ```

   This starts a small local server and opens the game in your browser at http://127.0.0.1:8765. Leave the terminal open while you play; `Ctrl+C` stops it. The game itself runs inside the page (Python in WebAssembly, via [Pyodide](https://pyodide.org)), so the first start needs an internet connection to fetch it (about 10 MB); after that it's cached.

   Saves stay in that browser: it autosaves, **Save** and **Load** use one slot, and **Game ▾** saves to and loads from files.

   **Where you start:** the start screen offers nine bookmarks: a mathematician at Göttingen in 1810 (the default), a philologist at the new Berlin university (1810), a naturalist at Heidelberg (1810), a philosopher in Berlin (1818), a chemist at Giessen (1824), a historian in Berlin (1834), a zoologist at Jena (1865), a political economist at Strasbourg (1872) and a psychologist at Leipzig (1879). The later ones play the world up to their year first; the first time, that takes a while (up to a minute natively, more in the browser).

   **Or in a terminal:** `uv run python -m doktorvater.ui` (add `--bookmark leipzig_1879` to skip the start screen). Use a terminal of at least 140 × 40 characters with a Unicode font (on Windows, Windows Terminal). Terminal saves go to `saves/quicksave.json`; the two versions' save files are the same format.

### Controls

In the browser, hover over almost anything for an explanation, click a person's name to see what you know of them, and click a column header to sort.

| Key | Action |
|---|---|
| `n` | Next term |
| `a` | Auto-advance; it stops by itself when something needs you (`a` or `Esc` stops it sooner) |
| `s` / `l` | Save / load |
| `r` | Retire, from age 60 if an heir is willing (terminal; in the browser, the **Retire…** button) |
| `q` | Quit (terminal) |
| Mouse, `Tab`, arrows, `Enter` | Switch tabs, select rows, press buttons |

To put the browser version on a website, `uv run python -m doktorvater.web --build site` writes a static folder you can upload as is. This repository publishes it to GitHub Pages on every push to `main` (`.github/workflows/pages.yml`).

## The goal

**Build a lineage whose work lasts.** At the end comes *the Reckoning*. It reveals which findings were really sound and what they were really worth, and gives your lineage a score:

> your own work, plus ¾ of your students' work, plus ½ of your grand-students', plus ¼ of everyone further down.

The Reckoning shows two scores: the lineage *as the world saw it* and *as it really was*. Prestige earned in life by flashy, unsound work won't count at the end.

Beside each life the Reckoning also shows a **ledger**: what you did and what you let happen, from the petitions you signed or didn't to the students you turned away. It is never netted against contribution. The record keeps both.

The game is lost early if your scholar dies and no one in the lineage is close enough to carry on.

## Core concepts

### Time

A year has three terms: winter and summer (teaching) and the vacation. Each term your scholar has a budget of work-months, set by *Sitzfleisch* (capacity for sustained work). Obligations such as teaching come off the top. You split the rest on the **Allocation** tab:

- research and reading;
- advising your students;
- lecturing;
- fundraising;
- cultivating patrons (favor);
- correspondence (which keeps friendships alive and brings news of rivals);
- administration (influence over appointments).

Dull work costs more for scholars with low *Forbearance*, and some of it quietly slips back into research.

### Your scholar

| Stat | What it does |
|---|---|
| **Insight** | How *important* your findings are. Innate; peaks young. |
| **Rigor** | Whether your findings are *true*. Trainable. |
| **Breadth** | Working outside your own field. |
| **Erudition** | Learning that accumulates with every term of work. Loses value when a paradigm falls. |
| **Sitzfleisch** | How many months you can work per term. |
| **Forbearance** | Tolerance for scutwork. |
| **Charm** | Relationships and what happens in the room. |
| **Inspiration** | Multiplies your students' output. |
| **Respectability** | Standing with officials and ministries. |

**Insight and Rigor are hidden**, even your own heirs'. You see estimates that sharpen as you advise someone.

**Stress** (0–100) is the price of acting against your nature, your convictions or your circumstances: publishing in a hurry when you're a perfectionist, staying silent when you're courageous, debt, grief. It costs work-months from 25, 50 and 75, and at 75 you may break down for a term or more. Quiet vacations, friends nearby and time bring it down. Options that cost stress say so; hover over Stress to see what moved it.

### Research

- **Problems** belong to **research programs** (Higher Arithmetic, Electromagnetism, Comparative Philology and others) and sit in dependency trees: solving one opens the next.
- **You must find problems before you can work on them.** Reading, your advisor, seminars, friends and your own publications bring questions to light. Minor problems in your field are always known.
- **Pick a problem** on the **Research** tab. Progress depends on your stats, your field, your university's apparatus and who is working with you. Others race you for the same problems, and you hear rumors of their progress.
- **Finding something** gives you a choice: publish now, hold it a while (it grows in importance, but you risk being scooped), or rush an unfinished result (less sound).
- **Importance and soundness are uncertain.** Every finding has a public importance estimate and confidence, and a hidden truth. Later work that builds on it raises confidence; failures and replications can refute it, and refutations cascade down everything resting on it. The **Literature** tab lets you replicate others' results.
- The **Programs** tab shows each program's known questions as a tree, its health (progressive or degenerating), milestones, and your lineage's stake.
- **Fields are born.** History is there from the start; physiology, physical chemistry and psychology split off from their parents when enough work has been done in their programs (or at the latest by the end of their window). The first chair is founded, people whose work lies mostly in the new field move over (you're asked), and more chairs follow.
- **Fieldwork.** Problems marked ⚑ can only be worked on in the field: an archive trip in the vacation, a year in Italy or Greece, years in Egypt. Set out from the Research tab: it costs money and leave, takes you away from lectures, offices and students at home, and brings Erudition, risks and questions you would not have met at home, often in another field. Students can come along. You come home when the work is done, when the money runs out, or when you choose to.

### Students and succession

- **Recruiting:** every vacation term brings candidates with exam results and professors' letters. Both are noisy, and letters are sometimes inflated. Candidates without family money need a stipend you pay.
- **Advising:** your advising time is split by the attention you give each student on the **Students** tab. It trains them, sharpens your estimate of their hidden talent, and builds *affinity*.
- **Careers:** students take the doctorate after a few years and a published finding, then become *Privatdozenten*, unpaid lecturers waiting for a chair. Getting them chairs is how a lineage spreads.
- **Your heir:** when you die or retire, you continue as a living member of your lineage whose chain of affinity to you is strong enough (40 or more). Neglected students won't consider themselves yours.
- The **Lineage** tab shows the family tree.

### The university

- **Prestige** comes from publishing and fades over time. **Money** comes from salary and lecture fees and goes on your household, stipends and apparatus.
- **Chairs:** when a chair falls empty, the faculty decides a term later. You can lobby for your candidates by spending *favor*, *influence* or your own name. Strong universities poach professors, and you may be called away yourself.
- **Apparatus** (observatories, laboratories, libraries) speeds the programs it serves, compared with what's normal for the period. A few problems need it outright. Buy it yourself or petition the ministry for an institute (Research tab). An institute also brings salaried assistant posts that keep your doctors in academia.
- **Colleagues:** friendships and rivalries matter. Invite friends onto your problem, or put your students to work as your hands. As lead you divide the credit, and posterity knows who really did the work.
- The **Colleagues** and **Universities** tabs show the people and places.
- **Fifteen universities** across the German states: Bonn opens in 1818 and Strasbourg in 1872, and Landshut moves to Munich in 1826. Eminent professors elsewhere build schools of their own; the biggest get a name ("the Leipzig school"), listed under the Lineage tab.
- **Careers outside the chair:** most doctors never hold one. After the doctorate, about half take a post as a Gymnasium teacher, librarian, pastor, ministry official, physician, journalist, industrial chemist or the like. Each has its own duties, income and research pace, and the work goes on: they still publish, still belong to the lineage, can be heirs, and a strong record brings a call back to a chair. Your own heir chooses when they take the degree. Women who complete the doctorate take the careers open to them while the universities are closed to them.
- **Industry:** from the 1860s, dyestuff firms offer professors of chemistry contracts: money every year for a share of your research months, what you find under contract appears later, and the firm may hire your students away.
- **People:** click any name to see what *you* know of them and how you know it: a trait shows only once you've seen it at work ("Combative: refuted Weber's result, 1842"), and rumors can be wrong. From the same panel you can write to them, visit, share a result, ask for a recommendation, reconcile, mentor a student closely, lure someone else's student or lobby against a candidate. These are paid next term from your allocation's months (correspondence, cultivation, advising, administration); the Allocation tab shows what's planned.

### Paradigms

Some programs rest on a paradigm that can fall:

- field theory against action at a distance;
- structural chemistry against electrochemical dualism;
- the Neogrammarians against the older comparative philology.

**Anomalies** (◆ in the problems table) strain a paradigm, and you see only a noisy reading of the strain. Solve a challenger's **founding question** (★) too early and you'll be taken for a crank. Wait too long and someone else will solve it first.

Once a challenge opens, every chair holder in the field converts, waits or resists each year. Their students lean their way, so a big school is a voting bloc. When half the chairs have converted, the old programs fade, old apparatus and old learning lose value, and early converts are rewarded.

Declare your own stand on the **Programs** tab. And when your own student takes up the question that would overturn your life's work, you must decide whether to back them.

Each game, each field has its own temper: how much strain it bears, and how stubborn its chairs are. A revolution may come early, late or not before 1914.

### Offices

Eminence brings power over other people's work:

- **Journals.** Every result goes to the best journal in its field that will take it. A good venue adds prestige and belief, and counts for more in a paradigm fight. Editors favor friends and their own side, and they sometimes sit on papers.
- **Editing.** When an editorship falls vacant and you're among the best placed, it's offered to you; if you decline, the offer tells you who gets it instead. It costs a month a term. Your desk shows the notable submissions: your students', your rivals', and anything bearing on a paradigm. Accept them, send them to a referee, turn them down, or let them lie, though people notice.
- **Academies** elect members by vote. As a member you vote too, and you judge **prize questions** (§ in the problems table): an academy names an open problem, and a solution before the deadline wins.
- **The Nobel Prize** begins in 1901, in physics and chemistry. Professors nominate, and so may you.

Favoring your own school over better work may work, but colleagues may notice, and posterity keeps the list. The **Offices** tab shows the journals, academies, prizes and laureates.

### History

The 19th century happens to you: the Göttingen Seven, 1848, the wars of 1866 and 1870, the Kulturkampf, the Althoff system, and the exclusion of women and Jewish scholars from academic careers. Events ask you to sign, petition, appoint, endorse or keep silent.

## Tips for a first game

- **Read the Research tab first.** Take a minor problem you can finish in a few terms. Publishing early builds prestige and money.
- **Take students early** and advise them. Without an heir, your first death ends the game. Watch the affinity column.
- **Keep some reading in your allocation,** or you'll run out of good problems.
- **Don't rush everything.** Unsound results feel great until they're refuted, and the Reckoning remembers.
- **Use auto-advance (`a`).** It stops whenever a decision needs you.

## Content note

The game covers antisemitism, the exclusion of women, nationalism and war in 19th-century German universities. Your choices are institutional ones: petitions, appointments, endorsements, silences. The game never generates abusive text, and characters who are targeted keep their own agency and research.

## For developers

```sh
uv run pytest                                                   # tests, including determinism
uv run python -m doktorvater.sim --games 100 --policy school_builder --out runs.csv
uv run python -m doktorvater.sim --games 100 --set balance.research.noise_sd=0.4
uv run python -m doktorvater.tools.content                      # check the content: cycles, dates, reachability
uv run python -m doktorvater.tools.content --tree egyptology    # a program's problems as a tree
```

- **The engine** (`doktorvater/engine/`) is a pure, seeded, deterministic library. A save plus its seed reproduces a game exactly. UIs only read `engine.view.player_view(...)` and act through `engine.commands`.
- **Content and balance** (universities, disciplines, programs, events, paradigms, apparatus, fieldwork places, bookmarks, every tunable number) live in YAML in `doktorvater/content/`. `doktorvater.tools.content` checks it (dependency cycles, prerequisites dated after the problem, problems unreachable before 1914, emergence triggers that can't be met) and prints program trees.
- **Bookmarks** (`doktorvater/bookmarks.py`): a later start plays the world headless from 1810 with a fixed seed (the scenario's founder run by the `cautious` policy), caches it per bookmark and content, then seats the new founder with an old teacher, a friend and a rival.
- **The headless simulator** (`doktorvater/sim/`) plays many games with simple policies (`career_arc`, the default, plus `null`, `max_research`, `school_builder`, `cautious`, `prodigy_hunter`) and writes summary statistics, for balance tuning. Games run in parallel, one process per core (`--jobs N` to choose); the CSV is the same either way.
- **Design documents** are in `docs/`: start with `01_vision.md` for the full design and `08_mvp_spec.md` for what's being built. `09_open_questions.md` lists what's undecided, and [progress.md](docs/progress.md) tracks the milestones. `CLAUDE.md` is a brief for coding agents.

## License

Doktorvater is free to play, study, change and share for any noncommercial purpose, under the [PolyForm Noncommercial License 1.0.0](LICENSE). Commercial use needs a separate license from the author: ask by opening an issue.
