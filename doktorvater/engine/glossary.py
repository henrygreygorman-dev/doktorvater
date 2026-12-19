"""Hover text for traits and backgrounds: what they do, which way (directions, not numbers).

Built from content only (traits.yaml effects, stress.yaml, backgrounds.yaml), so it is the same for every game.
"""

from __future__ import annotations

from .content import Content

_ACTIONS = {"research": "research", "read": "reading", "advise": "advising", "lecture": "lecturing",
            "fundraise": "fundraising", "cultivate": "cultivating patrons", "correspond": "letters",
            "administration": "administration"}


def _arrows(v: float, big: float = 3.0) -> str:
    a = "\u2191" if v > 0 else "\u2193"
    return a * 2 if abs(v) >= big else a


def trait_text(content: Content, trait_id: str) -> str:
    t = content.traits.get(trait_id)
    if t is None:
        return trait_id
    lines = [t.description] if t.description else []
    lines += [e + "." if not e.endswith(".") else e for e in t.effects]
    sd = content.stress
    if sd is not None:
        names = sd.choice_names
        up = [names.get(k, k.replace("_", " ")) for k, by in sd.choices.items() if by.get(trait_id, 0) > 0]
        down = [names.get(k, k.replace("_", " ")) for k, by in sd.choices.items() if by.get(trait_id, 0) < 0]
        if up:
            lines.append("Stress \u2191 when you " + ", ".join(up) + ".")
        if down:
            lines.append("Stress \u2193 when you " + ", ".join(down) + ".")
        temp = sd.temperament.get(trait_id, {})
        if temp.get("per_month"):
            lines.append("Stress \u2191 from time spent on " + ", ".join(_ACTIONS.get(a, a) for a in temp["per_month"]) + ".")
        if temp.get("students_over"):
            lines.append(f"Stress \u2191 with more than {temp['students_over']['count']} students.")
        if temp.get("bench_share_over"):
            lines.append("Stress \u2191 in terms spent almost all at the bench.")
        if temp.get("relief_per_month"):
            when = " (in the vacation)" if temp.get("relief_vacation_only") else ""
            lines.append("Stress \u2193 from time spent on " + ", ".join(_ACTIONS.get(a, a) for a in temp["relief_per_month"]) + when + ".")
    return " ".join(lines) or t.name


def background_text(content: Content, background_id: str) -> str:
    b = content.backgrounds.get(background_id)
    if b is None:
        return background_id
    lines = []
    stats = [f"{s.capitalize()} {_arrows(v)}" for s, v in sorted(b.stat_mods.items(), key=lambda x: -x[1]) if v]
    if stats:
        lines.append("Gifts: " + ", ".join(stats) + ".")
    if abs(b.romantic_drift) >= 0.1:
        lines.append("Leans " + ("Romantic." if b.romantic_drift > 0 else "Rationalist."))
    money = []
    if b.capital:
        money.append(f"{b.capital:,.0f} marks to start")
    if b.private_income:
        money.append(f"{b.private_income:,.0f} a year of private income")
    if money:
        lines.append("Means: " + ", ".join(money) + ".")
    return " ".join(lines) or b.name


def glossary(content: Content) -> dict[str, dict[str, str]]:
    """{"traits": {id: text}, "backgrounds": {id: text}}."""
    return {"traits": {tid: trait_text(content, tid) for tid in content.traits},
            "backgrounds": {bid: background_text(content, bid) for bid in content.backgrounds}}
