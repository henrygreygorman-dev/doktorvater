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
    ActionType.ADVISE: "Advise",
    ActionType.LECTURE: "Lecture (extra)",
    ActionType.FUNDRAISE: "Fundraise",
    ActionType.CULTIVATE: "Cultivate",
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
    header.append(f"{p.ideology.replace('_', ' ').capitalize()}\n")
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
    if p.current_problem_id is None:
        return Text("Reading widely (no problem). Pick one from the table below.", style="italic")
    pr = view.problems[p.current_problem_id]
    t = Text()
    t.append(pr.name, style="bold")
    t.append(f"\n{pr.program_name} · {pr.discipline_id} · {pr.type} · importance ≈ {pr.importance_estimate:.1f}\n")
    t.append(f"{bar(pr.player_progress, 30)} {pr.player_progress:.0%}")
    if pr.player_months_left is not None:
        t.append(f"   ~{max(0.0, pr.player_months_left):.0f} research-months to go")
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
