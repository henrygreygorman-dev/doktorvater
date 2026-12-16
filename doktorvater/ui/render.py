"""Text rendering helpers for the UI. Pure functions of the PlayerView."""

from __future__ import annotations

from rich.console import Group
from rich.table import Table
from rich.text import Text

from doktorvater.engine.model import ActionType
from doktorvater.engine.view import PlayerView

STAT_LABELS = {
    "insight": "Insight",
    "rigor": "Rigor",
    "breadth": "Breadth",
    "erudition": "Erudition",
    "sitzfleisch": "Sitzfleisch",
    "forbearance": "Forbearance",
    "charm": "Charm",
    "inspiration": "Inspiration",
    "respectability": "Respectability",
}

ACTION_LABELS = {
    ActionType.RESEARCH: "Research",
    ActionType.READ: "Reading",
    ActionType.ADVISE: "Advise",
    ActionType.LECTURE: "Lecture (extra)",
    ActionType.FUNDRAISE: "Fundraise",
    ActionType.CULTIVATE: "Cultivate",
    ActionType.CORRESPOND: "Correspondence",
    ActionType.ADMINISTRATION: "Administration",
}

TERM_SHORT = {0: "W", 1: "S", 2: "V"}


def term_label(index: int) -> str:
    return f"{index // 3} {TERM_SHORT[index % 3]}"


def bar(fraction: float, width: int = 20) -> str:
    fraction = max(0.0, min(1.0, fraction))
    filled = int(round(fraction * width))
    return "█" * filled + "░" * (width - filled)


def money(view: PlayerView, amount: float) -> str:
    return f"{amount:,.0f} ℳ"


def character_panel(view: PlayerView) -> Group:
    p = view.player
    uni = view.universities.get(p.university_id or "")
    status = "" if p.alive else f" (died {p.death_year})"
    header = Text()
    header.append(p.name + "\n", style="bold")
    header.append(f"{p.position.value.capitalize()} of {p.discipline_id.capitalize()}, ")
    header.append(f"{uni.name if uni else 'no university'}\n")
    header.append(f"Age {p.age}{status} · {p.background.replace('_', ' ')} · {p.registered_religion}\n")
    axis = p.romantic_axis
    lean = "Romantic" if axis > 0.15 else "Rationalist" if axis < -0.15 else "between Romantic and Rationalist"
    header.append(f"{p.ideology.replace('_', ' ').capitalize()} (conviction {p.conviction:.0%}) · {lean}\n")
    header.append("Traits: " + (", ".join(x.capitalize() for x in p.traits) or "—") + "\n")

    t = Table.grid(padding=(0, 1), expand=True)
    t.add_column(justify="left", no_wrap=True)
    t.add_column(justify="right", no_wrap=True)
    for s, label in STAT_LABELS.items():
        v = p.stats[s]
        t.add_row(label, f"{v:5.1f} {bar(v / 20, 12)}")
    t.add_row("", "")
    t.add_row("Prestige", f"{p.prestige:,.1f}")
    t.add_row("Money", money(view, p.money))
    t.add_row("Favor / influence", f"{p.favor:.1f} / {p.influence:.1f}")
    est = sum(
        f.importance_estimate * f.confidence * f.authors.get(p.id, 0.0)
        for f in view.findings.values()
        if f.published_term is not None
    )
    t.add_row("Est. contribution", f"{est:,.1f}")
    if p.budget:
        b = p.budget
        t.add_row("", "")
        t.add_row("Work-months/term", f"{b.work_months:.2f}")
        t.add_row("Teaching", f"{b.teaching_months:.2f}")
        t.add_row("Scutwork cost", f"×{b.scutwork_multiplier:.2f}")
        t.add_row("Income/term", money(view, b.income_per_term))
        t.add_row("Household need/term", money(view, b.household_need_per_term))
        if b.in_debt:
            t.add_row(Text("In debt: worry costs work-months", style="bold red"), "")
    return Group(header, t)


def current_problem_text(view: PlayerView) -> Text:
    p = view.player
    if not p.alive:
        return Text("—")
    t = Text()
    if p.replicating_finding_id is not None:
        f = view.findings.get(p.replicating_finding_id)
        name = f"{', '.join(f.author_names)}’s “{f.problem_name}”" if f else "a finding"
        t.append(f"Replicating {name}: {p.replication_months_left:.1f} research-months left (this comes first).\n", style="cyan")
    if p.current_problem_id is None:
        t.append("Reading widely (no problem). Pick one from the table below.", style="italic")
        return t
    pr = view.problems[p.current_problem_id]
    t.append(pr.name, style="bold")
    if p.joined_lead:
        t.append(f"  (working on {p.joined_lead}'s problem: they lead and divide the credit)", style="cyan")
    t.append(f"\n{pr.program_name} · {pr.discipline_id} · {pr.type} · importance ≈ {pr.importance_estimate:.1f}\n")
    t.append(f"{bar(pr.player_progress, 30)} {pr.player_progress:.0%}")
    if pr.needs_equipment:
        t.append(f"\nYour university lacks {', '.join(pr.needs_equipment)}: no progress here.", style="bold red")
    elif pr.equipment_multiplier > 1.0:
        t.append(f"\nApparatus here: research ×{pr.equipment_multiplier:.2f}, ahead of the period's norm", style="dim")
    elif pr.equipment_multiplier < 1.0:
        t.append(f"\nApparatus here: research ×{pr.equipment_multiplier:.2f}, behind the period's norm", style="yellow")
    if pr.founds:
        t.append(f"\nThis would found {pr.founds}. Too early, and you'll be taken for a crank.", style="magenta")
    elif pr.anomaly_of:
        t.append(f"\nAn anomaly for {pr.anomaly_of}: solving it may save the paradigm, or sink it.", style="magenta")
    if pr.player_months_left is not None:
        t.append(f"   ~{max(0.0, pr.player_months_left):.0f} research-months to go")
    if p.team:
        t.append("\nWorking with you: ")
        t.append(", ".join(
            f"{m.name} ({'hands' if m.role == 'hands' else 'colleague'}"
            + ("" if m.same_university else ", by letter") + f", {m.work_share:.0%} of the work)"
            for m in p.team
        ), style="cyan")
    if pr.rumors:
        t.append("\nAlso said to be working on it: ")
        t.append(
            ", ".join(f"{view.characters[c].name} (~{v:.0%})" for c, v in pr.rumors.items()),
            style="yellow",
        )
    else:
        t.append("\nNobody else is known to be working on it.", style="dim")
    return t


def budget_text(view: PlayerView) -> Text:
    p = view.player
    b = p.budget
    if b is None:
        return Text("—")
    t = Text()
    t.append(f"Next term ({view.date_label}): {b.work_months:.2f} work-months, ")
    t.append(f"{b.teaching_months:.2f} on obligatory teaching (scutwork ×{b.scutwork_multiplier:.2f}).\n")
    if b.slipped_months > 0:
        t.append(f"Low Forbearance: {b.slipped_months:.2f} months of scutwork will slip into research.\n", style="yellow")
    t.append("\nEffective months by action:\n")
    for a, label in ACTION_LABELS.items():
        t.append(f"  {label:<16}{b.months.get(a, 0.0):6.2f}\n")
    t.append(f"\nIncome {b.income_per_term:,.0f} ℳ vs. household need {b.household_need_per_term:,.0f} ℳ per term.")
    return t


def students_header(view: PlayerView) -> Text:
    t = Text()
    t.append(f"Doctoral students: {len(view.students)} of {view.student_capacity} places. ", style="bold")
    if view.student_capacity == 0:
        t.append("Your position doesn't allow you to take students. ")
    t.append(
        "Insight and Rigor are estimates: they sharpen as you advise. Breadth and Charm you can see, and teach. "
        "Affinity below 40 means they won't carry on your work; it grows with advising and falls if a student gets under "
        "a quarter-month of your time in a term. Raise Advise in the Allocation tab; Attention splits it between students. "
        "New candidates come each summer vacation; stipends are paid from your money."
    )
    return t


def lineage_header(view: PlayerView) -> Text:
    t = Text()
    t.append(f"Estimated lineage score: {view.lineage_estimated_score:.1f}", style="bold")
    w = view.lineage_weights
    names = ["own work", "students", "grandstudents", "deeper"]
    parts = ", ".join(f"{names[min(i, 3)]} ×{x:g}" for i, x in enumerate(w))
    t.append(f"  ({parts}; estimates only)\n▶ you  ◆ played before  dim: dead.  ")
    if view.can_retire:
        t.append("Press r to retire and hand on the work.", style="cyan")
    return t

def tested_text(f) -> str:
    """Building-on successes and replications, e.g. '3 built on · ✓2 ✗1'."""
    parts = []
    if f.built_on:
        parts.append(f"{f.built_on} built on")
    if f.replications:
        ok = sum(r.confirmed for r in f.replications)
        bad = len(f.replications) - ok
        parts.append(f"✓{ok}" + (f" ✗{bad}" if bad else ""))
    return " · ".join(parts) or "untested"


def literature_header(view: PlayerView) -> Text:
    t = Text()
    t.append("Published work in your field and your lineage's. ", style="bold")
    t.append(
        "Confidence moves as findings are tested: each result built on them that works raises it; unexplained failures "
        "lower everything they rested on; replications move it most. Below 10% a finding counts as refuted. "
        "Select a row to replicate it (2–4 research-months; careless replicators can get it wrong)."
    )
    return t


def reckoning_text(view: PlayerView) -> Group | Text:
    r = view.reckoning
    if r is None:
        return Text(
            "Posterity's verdict comes when the game ends: which findings were sound, what they were really worth, "
            "and who got credit they didn't deserve (or lost credit they did).",
            style="italic",
        )
    head = Text()
    head.append("The reckoning\n", style="bold underline")
    head.append(f"Lineage score as the world saw it: {r.lineage_score_estimated:.1f}   ")
    head.append(f"As it really was: {r.lineage_score_revealed:.1f}\n", style="bold")
    head.append("Contribution and the ledger are never combined: the record keeps both.\n", style="dim italic")
    tree = Table(box=None, pad_edge=False, show_edge=False)
    tree.add_column("Scholar", justify="left", no_wrap=True)
    tree.add_column("Believed", justify="right")
    tree.add_column("Real", justify="right")
    tree.add_column("The ledger", justify="left", ratio=1)
    consequences: list[tuple[str, object]] = []
    for n in r.lineage:
        style = "green" if n.revealed_contribution > n.estimated_contribution * 1.25 + 0.1 else (
            "red" if n.revealed_contribution < n.estimated_contribution * 0.75 - 0.1 else "")
        tree.add_row("  " * n.depth + n.name, f"{n.estimated_contribution:.1f}",
                     Text(f"{n.revealed_contribution:.1f}", style=style), ledger_cell(n.ledger))
        consequences += [(n.name, e) for e in n.ledger if e.kind in ("consequence", "accomplishment")]

    def flist(title: str, items, style: str) -> Text:
        t = Text()
        t.append(f"\n{title}\n", style=f"bold {style}")
        if not items:
            t.append("  none\n", style="dim")
        for f in items:
            t.append(f"  {', '.join(f.authors)}: “{f.problem_name}” (importance {f.importance_revealed:.1f}, "
                     f"believed {f.importance_estimate:.1f}, confidence {f.confidence:.0%})\n")
        return t

    later = Text()
    if consequences:
        later.append("\nWhat the work became in other hands\n", style="bold")
        for name, e in consequences:
            later.append(f"  {name}: {e.text}\n")
    return Group(
        head,
        tree,
        later,
        flist("Sound work the world threw out (credit lost):", r.wrongly_refuted, "green"),
        flist("Errors the world still believes:", r.undetected_errors, "red"),
        flist("Your lineage's errors:", [f for f in r.lineage_findings if not f.sound], "red"),
    )

def ledger_cell(entries) -> Text:
    """Acts and knowing contributions in full; omissions smaller (dim). Consequences are listed apart."""
    t = Text()
    for e in entries:
        if e.kind in ("consequence", "accomplishment"):
            continue
        style = "dim" if e.kind == "omission" else "bold"
        who = f" ({', '.join(e.affected[:4])}{'…' if len(e.affected) > 4 else ''})" if e.affected else ""
        t.append(f"{e.text}{who}\n", style=style)
    t.rstrip()
    return t


def stake_text(s: float) -> Text:
    if s <= 0:
        return Text("")
    return Text(f"{s:.0%} " + bar(s, 6), style="bold green" if s >= 0.5 else "green" if s >= 0.2 else "")


def health_text(h: str) -> Text:
    return Text(h, style={"progressive": "green", "degenerating": "red", "young": "dim", "quiet": "dim"}.get(h, ""))


def program_detail(v: PlayerView, pr) -> Group:
    """A program's questions as the player knows them, as a dependency tree (04 "Programs in play")."""
    head = Text()
    head.append(f"{pr.name}\n", style="bold")
    head.append(f"Health: ")
    head.append_text(health_text(pr.health))
    if pr.health not in ("young", "quiet"):
        head.append(f" — of the last twenty years' results, {pr.built_on_share:.0%} have been built on, "
                    f"{pr.refuted_share:.0%} refuted.")
    head.append("\nOnly questions you know of are listed; others may be out there. Reading, your students, "
                "colleagues and friends bring more to light.\n", style="dim italic")
    if pr.solved_minor:
        head.append(f"{pr.solved_minor} minor results in this program are not listed one by one.\n", style="dim")
    lines = Text()
    for q in pr.problems:
        indent = "  " * min(q.depth, 4)
        if q.status == "solved":
            style = "green" if q.lineage else "dim"
            who = ", ".join(n.split()[-1] for n in q.authors)
            conf = f", {q.confidence:.0%} confidence" if q.confidence is not None else ""
            lines.append(f"{indent}✓ {q.name}", style=style)
            lines.append(f"  ({who}{conf}, importance ≈ {q.importance_estimate:.1f})\n", style="dim")
        else:
            lines.append(f"{indent}○ {q.name}", style="bold" if not q.minor else "")
            extra = f"  importance ≈ {q.importance_estimate:.1f}"
            if q.working:
                extra += " · working on it: " + ", ".join(q.working)
            lines.append(extra + "\n", style="cyan" if q.working else "dim")
    return Group(head, lines)


def friendship_text(f: float) -> str:
    if f >= 40:
        return f"friend {f:+.0f}"
    if f <= -20:
        return f"rival {f:+.0f}"
    return f"{f:+.0f}" if abs(f) >= 1 else ""


def universities_header(v: PlayerView) -> str:
    lines = [
        "Chairs are filled by each university's full professors, the term after they fall vacant: by reputation, "
        "Respectability, friendships with them and with the candidate's teachers, and lobbying. Strong universities "
        "call professors away from weaker ones; ministries fund chairs where their universities fall behind.",
    ]
    if v.vacancies:
        lines.append("")
        lines.append("Open now (decided next term; best-known candidates first):")
        for vac in v.vacancies:
            rank = "chair" if vac.rank == "ordinarius" else "extraordinary professorship"
            people = sorted((v.characters[c] for c in vac.candidate_ids if c in v.characters), key=lambda c: -c.prestige)
            names = ", ".join(c.name for c in people[:5]) + (f" and {len(people) - 5} more" if len(people) > 5 else "")
            backed = [v.characters[c].name for c in vac.player_lobbied_for if c in v.characters]
            lines.append(
                f"  {vac.university_name}, {rank} of {vac.discipline_id}: {names or 'no candidates yet'}"
                + (f" — you backed {', '.join(backed)}" if backed else "")
            )
    return "\n".join(lines)


# --- paradigms (04 "Paradigm shifts") ---------------------------------------------------------

STANCE_STYLE = {"converts": "green", "waits": "", "resists": "red"}
STRAIN_STYLE = {"quiet": "dim", "murmurs": "", "strained": "yellow", "in crisis": "bold red"}


def paradigm_status_text(pv) -> Text:
    if pv.status == "challenging":
        return Text(f"challenging since {pv.founded_year}" + (" (crank?)" if pv.crank else ""), style="magenta")
    if pv.status == "adopted":
        return Text(f"won the chairs {pv.adopted_year}", style="green")
    if pv.status == "superseded":
        return Text("superseded", style="dim")
    if pv.status == "dormant":
        return Text("not yet founded", style="dim")
    return Text("reigning")


def strain_text(label: str | None) -> Text:
    return Text(label or "", style=STRAIN_STYLE.get(label or "", ""))


def paradigm_detail(v: PlayerView, pv) -> Text:
    t = Text()
    t.append(f"{pv.name}", style="bold")
    t.append(f"  ({', '.join(pv.disciplines)})\n")
    t.append("Status: ")
    t.append_text(paradigm_status_text(pv))
    t.append("\n")
    if pv.programs:
        t.append(f"Programs: {', '.join(pv.programs)}\n", style="dim")
    if pv.challenged_by and pv.strain_label:
        t.append("Strain, as you read it: ")
        t.append_text(strain_text(pv.strain_label))
        t.append(f". {pv.challenged_by} waits in the wings. Anomalies left open, anomalies solved the wrong way and "
                 "refutations strain a paradigm; Insight and Rigor sharpen your reading. Found the challenger before "
                 "the strain is real and you'll be taken for a crank.\n", style="")
    if pv.challenges:
        if pv.hinge:
            t.append(f"Its founding question: “{pv.hinge}”.\n")
        elif pv.status == "dormant":
            t.append("Its founding question is not known to you yet.\n", style="dim")
        if pv.founder:
            t.append(f"Founded by {pv.founder} in {pv.founded_year}" + (", to cries of crankery" if pv.crank else "") + ".\n")
    if pv.status == "challenging":
        t.append(f"\nThe campaign: {pv.converts} of {pv.chairs} ordinarii in the field have converted; it wins at half. "
                 "Each chair weighs the evidence, its own stake in the old programs, age, its teacher's side and "
                 "its feelings about the founder, every year. Your students in chairs lean your way.\n")
        t.append("Your stand: ")
        t.append(pv.player_stance or ("no say (not teaching in the field)" if not pv.can_declare else "undeclared"),
                 style=STANCE_STYLE.get(pv.player_stance or "", "dim"))
        t.append("\n")
        for s in pv.stances:
            t.append(f"  {s.stance:<9}", style=STANCE_STYLE.get(s.stance, ""))
            t.append(f" {s.name}" + (f", {s.university}" if s.university else ""))
            if s.founder:
                t.append("  (founder)", style="magenta")
            if s.lineage:
                t.append("  (your lineage)", style="cyan")
            t.append("\n")
    return t
