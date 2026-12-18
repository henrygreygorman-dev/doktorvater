"""Offices (03 "High-prestige offices", 08 M8): journals, academies, prize questions, the Nobel.

- **Journals.** Every finding goes to the most reputable journal in its field that will take
  it. Editors (characters) accept, turn down or sit on papers, with an eye to the author's
  standing, their friendship and the editor's side in a paradigm fight. A good venue adds
  prestige and belief; a journal's reputation rises with what it prints and falls with
  refutations and with famous rejections later vindicated.
- **Editorship** falls vacant when an editor dies, retires or leaves the field. The player is
  offered it when among the best placed; refusing names who gets it instead. The editor's
  desk shows only notable submissions (the lineage, rivals, a paradigm's founding question or
  an anomaly): accept, ask for revisions (a Rigor check), turn down or sit on it.
- **Academies** elect members by the members' standing of candidates; the player votes when
  a member and the slate involves their lineage or a rival. Favoritism is a Respectability
  gamble, and posterity keeps the list.
- **Prize questions** on real open problems: everyone in the field hears of them, NPCs are
  drawn to them, a solution before the deadline wins, otherwise the best essay may.
- **The Nobel Prize** from 1901 in physics and chemistry: professors nominate, Stockholm
  decides by nominations and visible work; posterity notes who was passed over.
"""

from __future__ import annotations

import math

from .. import formulas as F
from ..content import AcademyDef, Content, JournalDef
from ..decisions import open_decision, register_resolver
from ..model import (
    AcademyState, Character, Decision, DecisionOption, EditorTerm, Finding, GameState, JournalState, NobelPrize,
    Position, PrizeQuestion, Submission,
)
from .relationships import friendship

EDITOR_OFFER = "editor_offer"
EDITOR_DESK = "editor_desk"
ACADEMY_VOTE = "academy_vote"
PRIZE_JUDGE = "prize_judge"
NOBEL_NOMINATE = "nobel_nominate"
ABSTAIN = "__abstain__"
DESK_OPTIONS = ("accept", "revise", "reject", "sit")
EDITOR_POSITIONS = (Position.ORDINARIUS, Position.EXTRAORDINARIUS)
ACADEMY_POSITIONS = (Position.ORDINARIUS, Position.EXTRAORDINARIUS, Position.EMERITUS)


# --- bookkeeping ------------------------------------------------------------------------------


def seed(state: GameState, content: Content) -> None:
    """Journals and academies that exist this year get a state (also for saves from before M8)."""
    year = state.date.year
    b = content.balance.offices
    for jid in sorted(content.journals):
        jd = content.journals[jid]
        if jd.founded <= year and jid not in state.journals:
            state.journals[jid] = JournalState(id=jid, reputation=jd.reputation)
            if jd.founded == year:
                state.add_log(f"The {jd.name} is founded.", kind="office")
    for aid in sorted(content.academies):
        ad = content.academies[aid]
        if ad.founded <= year and aid not in state.academies:
            state.academies[aid] = AcademyState(
                id=aid, next_prize_year=max(year, ad.founded) + state.rng.randint(1, b.prize_interval))
            if ad.founded == year:
                state.add_log(f"The {ad.name} is founded.", kind="office")


def setup(state: GameState, content: Content) -> None:
    """At the start of a game: editors for existing journals, and academies half full. No offers to the player."""
    seed(state, content)
    for jid in sorted(state.journals):
        cands = _editor_candidates(state, content, content.journals[jid], exclude={state.player_character_id})
        if cands:
            _install(state, content.journals[jid], state.journals[jid], cands[0], quiet=True)
    for aid in sorted(state.academies):
        ad, ast = content.academies[aid], state.academies[aid]
        for _ in range(ad.seats // 2):
            slate = _slate(state, content, ad, ast)
            if not slate:
                break
            _elect(state, content, ad, ast, slate[0][0], quiet=True)


def editor_of(state: GameState, journal_id: str) -> Character | None:
    js = state.journals.get(journal_id)
    c = state.characters.get(js.editor_id or "") if js is not None else None
    return c if c is not None and c.alive else None


def journals_edited(state: GameState, cid: str) -> list[str]:
    return [jid for jid, js in sorted(state.journals.items()) if js.editor_id == cid]


def academy_of(state: GameState, cid: str) -> str | None:
    return next((aid for aid, a in sorted(state.academies.items()) if cid in a.member_ids), None)


def office_months(state: GameState, content: Content, c: Character) -> float:
    """Months a term the offices take, an obligation like teaching."""
    b = content.balance.offices
    m = b.editor_months * len(journals_edited(state, c.id))
    if academy_of(state, c.id) is not None:
        m += b.academy_months
    return m


def editor_disciplines(state: GameState, content: Content, cid: str) -> set[str]:
    return {d for jid in journals_edited(state, cid) for d in content.journals[jid].disciplines}


def journals_for(state: GameState, content: Content, discipline_id: str) -> list[tuple[JournalDef, JournalState]]:
    """The field's journals, most reputable first."""
    out = [(content.journals[jid], js) for jid, js in state.journals.items()
           if discipline_id in content.journals[jid].disciplines]
    return sorted(out, key=lambda x: (-x[1].reputation, x[0].id))


def _lineage_depths(state: GameState, root: str) -> dict[str, int]:
    from .lineage import descendants

    return {e.character_id: e.depth for e in descendants(state, root)}


def merit_true(state: GameState, discipline_id: str | None = None) -> dict[str, float]:
    """Posterity's measure (hidden): the true importance of sound published work, by author."""
    out: dict[str, float] = {}
    for f in state.findings.values():
        if f.published and f.sound_true and (discipline_id is None or state.problems[f.problem_id].discipline_id == discipline_id):
            for a in f.authors:
                out[a.character_id] = out.get(a.character_id, 0.0) + f.importance_true * a.credit_share
    return out


def merit_visible(state: GameState, discipline_id: str | None = None) -> dict[str, float]:
    """What the world can see: published work not refuted, by importance estimate and confidence."""
    from .testing import estimated_contribution

    out: dict[str, float] = {}
    for f in state.findings.values():
        if f.published and not f.refuted and (discipline_id is None or state.problems[f.problem_id].discipline_id == discipline_id):
            for a in f.authors:
                out[a.character_id] = out.get(a.character_id, 0.0) + estimated_contribution(f, a.credit_share)
    return out


def _notify(state: GameState, text: str) -> None:
    if state.player.alive:
        open_decision(state, "notice", text, [DecisionOption(id="ok", label="Noted")],
                      character_id=state.player_character_id)


def _names(state: GameState, f: Finding) -> str:
    return " and ".join(state.characters[a.character_id].name for a in f.authors)


def _relation(state: GameState, cid: str) -> str:
    rb_f = friendship(state, state.player_character_id, cid)
    return " (a friend)" if rb_f >= 40 else " (your rival)" if rb_f <= -20 else ""


# --- submission: where a finding appears ----------------------------------------------------------


def _editor_stance(state: GameState, content: Content, editor: Character, f: Finding) -> float:
    """+1 if the paper serves a challenger the editor converted to, -1 if they resist it, small - if they wait."""
    from .paradigms import status

    pid = content.programs[f.program_id].paradigm_id
    pd = content.paradigms.get(pid)
    if pd is None or pd.challenges is None or status(state, pd.id) != "challenging":
        return 0.0
    st = state.paradigms[pd.id].stances.get(editor.id, "waits")
    return {"converts": 1.0, "resists": -1.0, "waits": -0.3}[st]


def acceptance(state: GameState, content: Content, f: Finding, js: JournalState, editor: Character | None) -> float:
    """Chance an (NPC) editor takes the paper."""
    from .paradigms import premature

    b = content.balance.offices
    lead = state.characters[f.authors[0].character_id]
    x = b.accept_base + b.accept_importance * math.log(max(0.05, f.importance_estimate) / b.importance_ref)
    x -= b.accept_reputation * (js.reputation - 50.0) / 50.0
    x += b.accept_prestige * math.log1p(max(0.0, lead.prestige) / 100.0)
    if editor is not None and editor.id != lead.id:
        x += b.accept_friendship * friendship(state, editor.id, lead.id) / 100.0
        x += b.accept_paradigm * _editor_stance(state, content, editor, f)
    if f.problem_id in content.challenger_by_hinge() and premature(state, content, f.problem_id):
        x -= b.accept_crank
    return F.sigmoid(x)


def _desk_reason(state: GameState, content: Content, f: Finding) -> str | None:
    """Why a submission surfaces on the player's desk (None: routine, handled by the journal's staff)."""
    b = content.balance.offices
    pl = state.player
    authors = [a.character_id for a in f.authors]
    depths = _lineage_depths(state, pl.id)
    mine = [cid for cid in authors if 0 < depths.get(cid, 99) <= b.desk_depth]
    if mine:
        return "your student" if depths[mine[0]] == 1 else "from your school"
    rb = content.balance.relationships
    if any(friendship(state, pl.id, cid) <= rb.rival_threshold for cid in authors):
        return "from a rival"
    hinges = content.challenger_by_hinge()
    if f.problem_id in hinges:
        return f"it would found {hinges[f.problem_id].name}"
    if state.problems[f.problem_id].is_anomaly:
        return "it bears on an anomaly"
    return None


def _set_venue(f: Finding, jid: str | None, kind: str) -> None:
    f.venue_id = jid
    f.venue_kind = kind  # type: ignore[assignment]


def submit(state: GameState, content: Content, f: Finding) -> bool:
    """Send a finished paper out. True: print it now; False: it is in press or on the player's desk."""
    b = content.balance.offices
    f.held = False
    f.hold_until_term = None
    p = state.problems[f.problem_id]
    options = journals_for(state, content, p.discipline_id)
    if not options:
        _set_venue(f, None, "proceedings")  # the field has no journal yet
        return True
    pid = state.player_character_id
    lead = state.characters[f.authors[0].character_id]
    for jd, js in options:
        if jd.id in f.tried_journal_ids:
            continue
        ed = editor_of(state, jd.id)
        if ed is not None and ed.id == pid:
            _set_venue(f, jd.id, "journal")
            if any(a.character_id == pid for a in f.authors):
                return True  # your own journal takes your work
            reason = _desk_reason(state, content, f)
            on_desk = sum(1 for d in state.pending_decisions if d.kind == EDITOR_DESK)
            if reason is None or on_desk >= b.desk_max:
                return True
            f.in_press = True
            state.submissions.append(Submission(finding_id=f.id, journal_id=jd.id))
            _open_desk(state, content, f, jd, reason)
            return False
        if state.rng.bernoulli(acceptance(state, content, f, js, ed)):
            _set_venue(f, jd.id, "journal")
            rival = ed is not None and ed.id != lead.id and friendship(state, ed.id, lead.id) <= content.balance.relationships.rival_threshold
            if ed is not None and state.rng.bernoulli(b.delay_chance * (2.0 if rival else 1.0)):
                f.in_press = True
                state.submissions.append(Submission(finding_id=f.id, journal_id=jd.id,
                                                    until_term=state.date.index + 1, sat_on_by=ed.id))
                return False
            return True
        _turn_down(state, f, jd, js, ed)
    _set_venue(f, None, "private")
    return True


def _turn_down(state: GameState, f: Finding, jd: JournalDef, js: JournalState, editor: Character | None) -> None:
    f.tried_journal_ids.append(jd.id)
    js.rejected[f.id] = editor.id if editor is not None else ""
    if any(a.character_id == state.player_character_id for a in f.authors):
        who = f" ({editor.name})" if editor is not None else ""
        state.add_log(f"The {jd.name}{who} turns down {_names(state, f)}'s paper on “{state.problems[f.problem_id].name}”.",
                      kind="office", character_ids=[a.character_id for a in f.authors])


def venue_effects(state: GameState, content: Content, f: Finding) -> float:
    """At print: the venue's mark on belief; returns the prestige multiplier."""
    b = content.balance.offices
    if f.venue_kind == "journal" and f.venue_id in state.journals:
        js = state.journals[f.venue_id]
        f.venue_reputation = round(js.reputation, 2)
        f.confidence_logodds = round(f.confidence_logodds + b.venue_confidence * (js.reputation - 50.0) / 50.0, 4)
        js.printed += 1
        mult = b.venue_prestige_base + b.venue_prestige_span * js.reputation / 100.0
        gain = b.reputation_gain * min(3.0, f.importance_estimate / b.importance_ref) * (1.0 - js.reputation / 100.0)
        js.reputation = round(min(100.0, js.reputation + gain), 3)
        return mult
    if f.venue_kind == "private":
        f.confidence_logodds = round(f.confidence_logodds + b.private_confidence, 4)
        return b.private_prestige
    _set_venue(f, None, "proceedings")
    return 1.0


def evidence_weight(content: Content, f: Finding) -> float:
    """How much a printed finding counts as evidence in a paradigm campaign: reputable journals count more."""
    if f.venue_kind == "journal" and f.venue_reputation is not None:
        return 0.5 + f.venue_reputation / 100.0
    if f.venue_kind == "private":
        return content.balance.offices.evidence_private
    return 1.0


def tick_press(state: GameState, content: Content) -> None:
    """At the start of a term: papers whose time has come are printed; sitting on one may be noticed."""
    from .research import print_finding

    b = content.balance.offices
    pid = state.player_character_id
    now = state.date.index
    for sub in list(state.submissions):
        if not any(s is sub for s in state.submissions):
            continue  # printing an earlier one scooped it
        f = state.findings.get(sub.finding_id)
        if f is None or f.scooped or f.withdrawn or state.problems[f.problem_id].closed:
            state.submissions.remove(sub)
            if f is not None:
                f.in_press = False
            continue
        if sub.until_term is None:
            continue
        if sub.sat_on_by == pid and state.player.alive and state.rng.bernoulli(b.sit_noticed):
            _sitting_noticed(state, content, f, sub)
        if now >= sub.until_term:
            state.submissions.remove(sub)
            f.in_press = False
            print_finding(state, content, f)


def _sitting_noticed(state: GameState, content: Content, f: Finding, sub: Submission) -> None:
    b = content.balance.offices
    pl = state.player
    pl.stats_true.set("respectability", pl.stats_true.respectability - b.sit_respectability)
    for a in f.authors:
        if a.character_id != pl.id:
            rel = state.relationship(pl.id, a.character_id)
            rel.friendship = max(-100.0, rel.friendship + b.sit_friendship)
            rel.history.append(f"sat on their paper ({state.date.year})")
    sub.sat_on_by = None  # once noticed, it can't be quietly held any longer
    state.add_log(f"Word gets round that {pl.name} is sitting on {_names(state, f)}'s paper on "
                  f"“{state.problems[f.problem_id].name}”.", kind="office",
                  character_ids=[pl.id, *(a.character_id for a in f.authors)])
    _notify(state, f"Word gets round that you have been sitting on {_names(state, f)}'s paper. Your respectability "
                   "suffers, and they will not forget it.")


def on_scooped(state: GameState, f: Finding) -> None:
    """An in-press paper lost its priority. If the player was sitting on it, that goes on the ledger."""
    from .events import add_ledger

    for sub in list(state.submissions):
        if sub.finding_id != f.id:
            continue
        state.submissions.remove(sub)
        if sub.sat_on_by == state.player_character_id and state.player.alive:
            add_ledger(state, state.player, "act",
                       f"Sat on {_names(state, f)}'s paper on “{state.problems[f.problem_id].name}”; "
                       "they lost priority.", [a.character_id for a in f.authors], source="editor_desk")
    f.in_press = False


def on_refuted(state: GameState, content: Content, f: Finding) -> None:
    if f.venue_kind == "journal" and f.venue_id in state.journals:
        js = state.journals[f.venue_id]
        js.reputation = round(max(0.0, js.reputation - content.balance.offices.reputation_refuted), 3)


# --- the editor's desk ---------------------------------------------------------------------------


def _open_desk(state: GameState, content: Content, f: Finding, jd: JournalDef, reason: str) -> None:
    p = state.problems[f.problem_id]
    rivals = sorted(cid for cid in p.progress_rumor if cid not in {a.character_id for a in f.authors})
    others = (" You know that " + ", ".join(state.characters[r].name for r in rivals) + " also work on it.") if rivals else ""
    open_decision(
        state, EDITOR_DESK,
        f"On your desk at the {jd.name} ({reason}): {_names(state, f)}, “{p.name}” "
        f"(importance ≈ {f.importance_estimate:.1f}).{others} Nobody else has seen it yet.",
        [DecisionOption(id="accept", label="Accept it for the next number"),
         DecisionOption(id="revise", label="Send it to a referee (a Rigor check; it costs them a term)"),
         DecisionOption(id="reject", label="Turn it down (it goes elsewhere)"),
         DecisionOption(id="sit", label="Let it lie a while (others may publish first; it may be noticed)")],
        character_id=state.player_character_id, payload={"finding_id": f.id, "journal_id": jd.id},
    )


@register_resolver(EDITOR_DESK)
def _resolve_desk(state: GameState, content: Content, d: Decision, option_id: str) -> None:
    from .research import print_finding

    b = content.balance.offices
    f = state.findings.get(d.payload["finding_id"])
    jid = d.payload["journal_id"]
    sub = next((s for s in state.submissions if s.finding_id == d.payload["finding_id"]), None)
    if f is None or sub is None or f.scooped or state.problems[f.problem_id].closed:
        if sub is not None:
            state.submissions.remove(sub)
        if f is not None:
            f.in_press = False
        return
    js = state.journals[jid]
    js.desk[option_id] = js.desk.get(option_id, 0) + 1
    pl = state.player
    p = state.problems[f.problem_id]
    authors = [a.character_id for a in f.authors]

    def befriend(delta: float, note: str | None = None) -> None:
        for cid in authors:
            if cid != pl.id:
                rel = state.relationship(pl.id, cid)
                rel.friendship = max(-100.0, min(100.0, rel.friendship + delta))
                if note:
                    rel.history.append(f"{note} ({state.date.year})")

    if option_id == "accept":
        state.submissions.remove(sub)
        f.in_press = False
        print_finding(state, content, f)
    elif option_id == "revise":
        befriend(b.revise_friendship)
        if not f.sound_true and state.rng.bernoulli(min(0.95, b.revise_catch * pl.stats_true.rigor)):
            state.submissions.remove(sub)
            f.in_press = False
            f.withdrawn = True
            lead = state.characters[authors[0]]
            p.progress_true[lead.id] = max(p.progress_true.get(lead.id, 0.0), b.revise_progress * p.difficulty)
            if lead.alive and lead.current_problem_id is None and lead.joined_id is None:
                lead.current_problem_id = p.id
            state.add_log(f"A referee for the {content.journals[jid].name} finds an error in {_names(state, f)}'s paper on "
                          f"“{p.name}”; it goes back to them.", kind="office", character_ids=authors)
            _notify(state, f"Your referee found an error in {_names(state, f)}'s paper on “{p.name}”. It goes back to "
                           "them; the journal printed nothing it would have had to retract.")
        else:
            sub.until_term = state.date.index + 1
            f.confidence_logodds = round(f.confidence_logodds + b.revise_confidence, 4)
    elif option_id == "reject":
        befriend(b.reject_friendship, "turned down their paper")
        state.submissions.remove(sub)
        f.in_press = False
        f.tried_journal_ids.append(jid)
        js.rejected[f.id] = pl.id
        state.add_log(f"The {content.journals[jid].name} turns down {_names(state, f)}'s paper on “{p.name}”.",
                      kind="office", character_ids=[pl.id, *authors])
        if submit(state, content, f):
            print_finding(state, content, f)
    else:  # sit
        sub.until_term = state.date.index + b.sit_terms
        sub.sat_on_by = pl.id


# --- editorships ---------------------------------------------------------------------------------


def _editor_candidates(state: GameState, content: Content, jd: JournalDef, exclude: set[str] | None = None) -> list[Character]:
    b = content.balance.offices
    exclude = exclude or set()
    busy = {js.editor_id for js in state.journals.values() if js.editor_id}
    year = state.date.year
    cands = [c for c in state.living_characters()
             if c.position in EDITOR_POSITIONS and c.discipline_id in jd.disciplines and c.id not in busy
             and c.id not in exclude and c.age(year) < b.editor_retire_age - 5]
    scored = [(c.prestige * state.rng.lognormal_noise(0.2), c) for c in cands]
    return [c for _, c in sorted(scored, key=lambda x: (-x[0], x[1].id))]


def _needs_editor(state: GameState, content: Content, jd: JournalDef, js: JournalState) -> bool:
    if js.offer_pending:
        return False
    c = state.characters.get(js.editor_id or "")
    if c is None or not c.alive or c.position in (Position.NONE, Position.STUDENT) or c.discipline_id not in jd.disciplines:
        return True
    return c.id != state.player_character_id and c.age(state.date.year) >= content.balance.offices.editor_retire_age


def _end_term(state: GameState, js: JournalState) -> None:
    if js.editors and js.editors[-1].to_year is None:
        js.editors[-1].to_year = state.date.year
    js.editor_id = None


def _install(state: GameState, jd: JournalDef, js: JournalState, c: Character, quiet: bool = False) -> None:
    _end_term(state, js)
    js.editor_id = c.id
    js.editors.append(EditorTerm(character_id=c.id, from_year=state.date.year))
    if not quiet:
        state.add_log(f"{c.name} becomes editor of the {jd.name}.", kind="office", character_ids=[c.id])


def appoint(state: GameState, content: Content, jd: JournalDef, exclude: set[str] | None = None) -> None:
    """Fill an editorship: offered to the player if among the best placed, else the best-placed NPC."""
    b = content.balance.offices
    js = state.journals[jd.id]
    _end_term(state, js)
    cands = _editor_candidates(state, content, jd, exclude)
    if not cands:
        return
    pl = state.player
    top = cands[: b.editor_offer_rank]
    if pl.alive and any(c.id == pl.id for c in top):
        nxt = next((c for c in cands if c.id != pl.id), None)
        js.offer_pending = True
        heir = (f" If you decline, it will most likely go to {nxt.name}{_relation(state, nxt.id)}." if nxt else "")
        open_decision(
            state, EDITOR_OFFER,
            f"The editorship of the {jd.name} is yours if you want it. It costs about {b.editor_months:.0f} month a "
            "term. You would see the field's results before anyone else, decide which get a hearing, and answer for "
            f"what the journal prints.{heir}",
            [DecisionOption(id="accept", label=f"Accept the {jd.name}"),
             DecisionOption(id="decline", label="Decline: stay at the bench")],
            character_id=pl.id, payload={"journal_id": jd.id, "offered_to": pl.id},
        )
        return
    _install(state, jd, js, cands[0])


@register_resolver(EDITOR_OFFER)
def _resolve_offer(state: GameState, content: Content, d: Decision, option_id: str) -> None:
    jd = content.journals[d.payload["journal_id"]]
    js = state.journals[jd.id]
    js.offer_pending = False
    pl = state.player
    offered = d.payload.get("offered_to", pl.id)
    if offered != pl.id:  # the scholar it was offered to has died; the journal looks elsewhere
        appoint(state, content, jd, exclude={offered})
        return
    if option_id == "accept" and pl.alive:
        _install(state, jd, js, pl)
        state.add_flag(f"editor_accepted:{pl.id}:{jd.id}")
        return
    state.add_flag(f"editor_declined:{pl.id}:{jd.id}")
    appoint(state, content, jd, exclude={pl.id})


def resign(state: GameState, content: Content, journal_id: str) -> None:
    js = state.journals.get(journal_id)
    if js is None or js.editor_id != state.player_character_id:
        raise ValueError("you don't edit that journal")
    state.add_log(f"{state.player.name} gives up the {content.journals[journal_id].name}.", kind="office",
                  character_ids=[state.player_character_id])
    appoint(state, content, content.journals[journal_id], exclude={state.player_character_id})


def _journals_year_end(state: GameState, content: Content) -> None:
    b = content.balance.offices
    for jid in sorted(state.journals):
        jd, js = content.journals[jid], state.journals[jid]
        rep = js.reputation + (b.reputation_base - js.reputation) * b.reputation_drift
        ed = editor_of(state, jid)
        if ed is not None:
            rep += b.editor_forbearance * (ed.stats_true.forbearance - 10.0)
        js.reputation = round(min(100.0, max(0.0, rep)), 3)
        _check_vindicated(state, content, jd, js)
        if _needs_editor(state, content, jd, js):
            appoint(state, content, jd)


def _check_vindicated(state: GameState, content: Content, jd: JournalDef, js: JournalState) -> None:
    """A rejection that proved important: the journal's reputation and the editor's respectability pay."""
    b = content.balance.offices
    founding = {ps.hinge_finding_id for ps in state.paradigms.values() if ps.status == "adopted" and ps.hinge_finding_id}
    for fid in sorted(js.rejected):
        if fid in js.vindicated:
            continue
        f = state.findings.get(fid)
        if f is None or not f.published or f.refuted:
            continue
        if (f.built_on >= b.vindicated_built_on and f.importance_estimate >= b.vindicated_importance) or fid in founding:
            js.vindicated.append(fid)
            js.reputation = round(max(0.0, js.reputation - b.reputation_vindicated), 3)
            ed = state.characters.get(js.rejected[fid])
            who = f" ({ed.name})" if ed is not None else ""
            if ed is not None and ed.alive:
                ed.stats_true.set("respectability", ed.stats_true.respectability - 1.0)
            state.add_log(f"The {jd.name}{who} once turned down {_names(state, f)}'s “{state.problems[f.problem_id].name}”, "
                          "which has proved important.", kind="office",
                          character_ids=[a.character_id for a in f.authors] + ([ed.id] if ed else []))


# --- academies ------------------------------------------------------------------------------------


def _standing(state: GameState, content: Content, ad: AcademyDef, members: list[Character], c: Character) -> float:
    from .rules import vote_penalty

    b = content.balance.offices
    s = c.prestige + b.election_respectability * c.stats_true.respectability
    s += b.election_friendship * sum(friendship(state, m.id, c.id) for m in members)
    if ad.university is not None and c.university_id == ad.university:
        s += b.election_local
    s -= vote_penalty(content, members, c)
    return s


def _slate(state: GameState, content: Content, ad: AcademyDef, ast: AcademyState) -> list[tuple[str, float]]:
    b = content.balance.offices
    members = [state.characters[m] for m in ast.member_ids if state.characters[m].alive]
    taken = {m for a in state.academies.values() for m in a.member_ids}
    cands = [c for c in state.living_characters()
             if c.position in ACADEMY_POSITIONS and c.id not in taken and not (ad.excludes_women and c.sex == "female")]
    scored = [(c.id, _standing(state, content, ad, members, c) * state.rng.lognormal_noise(b.election_noise)) for c in cands]
    scored.sort(key=lambda x: (-x[1], x[0]))
    return scored[: b.election_slate]


def _elect(state: GameState, content: Content, ad: AcademyDef, ast: AcademyState, cid: str, quiet: bool = False) -> None:
    b = content.balance.offices
    c = state.characters[cid]
    ast.member_ids.append(cid)
    ast.elected[cid] = state.date.year
    if quiet:
        return
    c.prestige += b.member_prestige
    c.stats_true.set("respectability", c.stats_true.respectability + b.member_respectability)
    state.add_log(f"{c.name} is elected to the {ad.name}.", kind="office", character_ids=[cid])
    if cid == state.player_character_id:
        _notify(state, f"You are elected to the {ad.name}. Members vote on new members, and its prize questions "
                       "may come before you.")


def _election(state: GameState, content: Content, ad: AcademyDef, ast: AcademyState) -> None:
    ast.member_ids = [m for m in ast.member_ids if state.characters[m].alive]
    if len(ast.member_ids) >= ad.seats or ast.slate:
        return
    slate = _slate(state, content, ad, ast)
    if not slate:
        return
    pl = state.player
    if pl.alive and pl.id in ast.member_ids and len(slate) >= 2:
        depths = _lineage_depths(state, pl.id)
        rb = content.balance.relationships
        stakes = any(cid in depths or friendship(state, pl.id, cid) <= rb.rival_threshold for cid, _ in slate)
        if stakes:
            ast.slate = [cid for cid, _ in slate]
            ast.slate_scores_true = {cid: round(s, 3) for cid, s in slate}
            opts = []
            for cid, _ in slate:
                c = state.characters[cid]
                uni = state.universities[c.university_id].name if c.university_id else "no post"
                tag = " — of your school" if cid in depths else _relation(state, cid)
                opts.append(DecisionOption(id=cid, label=f"{c.name} ({content.disciplines[c.discipline_id].name}, {uni}, "
                                                          f"prestige {c.prestige:.0f}){tag}"))
            opts.append(DecisionOption(id=ABSTAIN, label="Abstain"))
            open_decision(state, ACADEMY_VOTE, f"The {ad.name} elects a new member. Whom do you vote for?", opts,
                          character_id=pl.id, payload={"academy_id": ad.id})
            return
    _elect(state, content, ad, ast, slate[0][0])


@register_resolver(ACADEMY_VOTE)
def _resolve_vote(state: GameState, content: Content, d: Decision, option_id: str) -> None:
    b = content.balance.offices
    ad = content.academies[d.payload["academy_id"]]
    ast = state.academies[ad.id]
    scores = {cid: s for cid, s in ast.slate_scores_true.items() if state.characters[cid].alive}
    ast.slate, ast.slate_scores_true = [], {}
    if not scores:
        return
    if option_id in scores:
        scores[option_id] += b.player_vote
        _check_favoritism(state, content, option_id, [c for c in scores if c != option_id],
                          f"voted {state.characters[option_id].name} into the {ad.name}")
    winner = max(sorted(scores), key=lambda cid: scores[cid])
    _elect(state, content, ad, ast, winner)


def _check_favoritism(state: GameState, content: Content, chosen: str, others: list[str], what: str,
                      merit: dict[str, float] | None = None) -> None:
    """Choosing your own school over clearly better work: posterity sees it; colleagues may."""
    b = content.balance.offices
    pl = state.player
    if chosen not in _lineage_depths(state, pl.id) or chosen == pl.id:
        return
    merit = merit if merit is not None else merit_true(state)
    better = [o for o in others if merit.get(o, 0.0) > b.favoritism_margin * merit.get(chosen, 0.0) and merit.get(o, 0.0) > 0]
    if not better:
        return
    best = max(better, key=lambda o: merit[o])
    state.favors.append(f"{state.date.year}: {pl.name} {what}, over {state.characters[best].name}.")
    if state.rng.bernoulli(b.favoritism_noticed):
        pl.stats_true.set("respectability", pl.stats_true.respectability - b.favoritism_respectability)
        state.add_log(f"Colleagues remark that {pl.name} looks after their own.", kind="office", character_ids=[pl.id])


# --- prize questions --------------------------------------------------------------------------------


def prize_for(state: GameState, problem_id: str) -> PrizeQuestion | None:
    return next((q for q in state.prize_questions if q.problem_id == problem_id and q.status == "open"), None)


def _pose(state: GameState, content: Content, ad: AcademyDef, ast: AcademyState) -> None:
    from .awareness import learn
    from .problems import is_open

    b = content.balance.offices
    year = state.date.year
    ast.next_prize_year = year + b.prize_interval
    taken = {q.problem_id for q in state.prize_questions if q.status == "open"}
    hinges = content.challenger_by_hinge()
    open_named = [p for p in state.problems.values()
                  if not p.minor and is_open(state, p) and p.id not in taken and p.id not in hinges]
    if not open_named:
        return
    open_named.sort(key=lambda p: (-p.importance_estimate, p.id))
    pool = open_named[:8]
    p = state.rng.weighted_choice(pool, [max(0.05, x.importance_estimate) ** 1.5 for x in pool])
    q = PrizeQuestion(id=state.new_id("pq"), academy_id=ad.id, problem_id=p.id, posed_year=year,
                      deadline_year=year + b.prize_years)
    state.prize_questions.append(q)
    for c in state.living_characters():
        if c.discipline_id == p.discipline_id and c.position != Position.NONE:
            learn(state, c, p, f"The {ad.name} poses it as a prize question")
    state.add_log(f"The {ad.name} poses a prize question: “{p.name}” (deadline {q.deadline_year}, "
                  f"{ad.prize_money:.0f} marks).", kind="office")


def on_print(state: GameState, content: Content, f: Finding) -> None:
    """A solution printed before the deadline wins the prize outright."""
    q = prize_for(state, f.problem_id)
    if q is None or state.date.year > q.deadline_year:
        return
    _award(state, content, q, [(a.character_id, a.credit_share) for a in f.authors], "awarded")


def _award(state: GameState, content: Content, q: PrizeQuestion, winners: list[tuple[str, float]], kind: str) -> None:
    b = content.balance.offices
    ad = content.academies[q.academy_id]
    share = 1.0 if kind == "awarded" else b.accessit
    q.status = kind  # type: ignore[assignment]
    q.winner_ids = [cid for cid, _ in winners]
    q.awarded_year = state.date.year
    for cid, credit in winners:
        c = state.characters[cid]
        c.prestige += b.prize_prestige * share * credit
        c.money += ad.prize_money * share * credit
    names = " and ".join(state.characters[cid].name for cid, _ in winners)
    what = "the prize" if kind == "awarded" else "the prize for the best essay"
    p = state.problems[q.problem_id]
    state.add_log(f"The {ad.name} awards {what} on “{p.name}” to {names}.", kind="office", character_ids=q.winner_ids)
    if state.player_character_id in q.winner_ids:
        _notify(state, f"The {ad.name} awards you {what} on “{p.name}”.")


def _deadline(state: GameState, content: Content, q: PrizeQuestion) -> None:
    b = content.balance.offices
    p = state.problems[q.problem_id]
    ad = content.academies[q.academy_id]
    entries = [cid for cid in sorted(p.progress_true)
               if state.characters[cid].alive and p.progress_true[cid] >= b.prize_entry * p.difficulty]
    if not entries:
        q.status = "lapsed"
        state.add_log(f"No essay answers the {ad.name}'s question on “{p.name}”; the prize lapses.", kind="office")
        return
    pl = state.player
    ast = state.academies[q.academy_id]
    if pl.alive and pl.id in ast.member_ids and pl.id not in entries:
        sd = 0.35 * max(0.15, 1.0 - pl.stats_true.insight / 20.0)
        depths = _lineage_depths(state, pl.id)
        opts = []
        for cid in entries:
            c = state.characters[cid]
            seen = min(0.99, p.progress_true[cid] / p.difficulty * state.rng.lognormal_noise(sd))
            tag = " — of your school" if cid in depths else _relation(state, cid)
            opts.append(DecisionOption(id=cid, label=f"{c.name}: an essay perhaps {seen:.0%} of the way to a solution{tag}"))
        opts.append(DecisionOption(id=ABSTAIN, label="No award"))
        open_decision(state, PRIZE_JUDGE, f"The deadline for the {ad.name}'s question on “{p.name}” has passed without "
                                          "a solution. As a member you judge the essays.", opts,
                      character_id=pl.id, payload={"question_id": q.id})
        return
    quality = _essay_quality(state, p, entries)
    members = [m for m in ast.member_ids if state.characters[m].alive]
    scored = {cid: quality[cid] * state.rng.lognormal_noise(0.2)
              + 0.1 * sum(friendship(state, m, cid) for m in members if m != cid) / 100.0 for cid in entries}
    _award(state, content, q, [(max(sorted(scored), key=lambda x: scored[x]), 1.0)], "accessit")


def _essay_quality(state: GameState, p, entries: list[str]) -> dict[str, float]:
    return {cid: p.progress_true[cid] / p.difficulty * (0.5 + state.characters[cid].stats_true.rigor / 20.0) for cid in entries}


@register_resolver(PRIZE_JUDGE)
def _resolve_judge(state: GameState, content: Content, d: Decision, option_id: str) -> None:
    q = next((x for x in state.prize_questions if x.id == d.payload["question_id"]), None)
    if q is None or q.status != "open":
        return
    if option_id == ABSTAIN or option_id not in state.characters:
        q.status = "lapsed"
        return
    p = state.problems[q.problem_id]
    entries = [o.id for o in d.options if o.id != ABSTAIN and o.id in p.progress_true]
    quality = _essay_quality(state, p, entries) if option_id in entries else {}
    _check_favoritism(state, content, option_id, [e for e in entries if e != option_id],
                      f"gave the {content.academies[q.academy_id].name}'s prize to {state.characters[option_id].name}",
                      merit=quality)
    _award(state, content, q, [(option_id, 1.0)], "accessit")


def _academies_year_end(state: GameState, content: Content) -> None:
    year = state.date.year
    for aid in sorted(state.academies):
        ad, ast = content.academies[aid], state.academies[aid]
        _election(state, content, ad, ast)
        if ast.next_prize_year is not None and year >= ast.next_prize_year and ast.member_ids:
            _pose(state, content, ad, ast)
    for q in list(state.prize_questions):
        if q.status == "open" and year >= q.deadline_year:
            _deadline(state, content, q)


# --- the Nobel Prize ------------------------------------------------------------------------------


def _laureates(state: GameState) -> set[str]:
    return {n.laureate_id for n in state.nobels}


def nominees(state: GameState, content: Content, discipline_id: str, n: int) -> list[tuple[str, float]]:
    merit = merit_visible(state, discipline_id)
    won = _laureates(state)
    cands = [(cid, m) for cid, m in merit.items()
             if m > 0 and cid not in won and state.characters[cid].alive]
    cands.sort(key=lambda x: (-x[1], x[0]))
    return cands[:n]


def can_nominate(state: GameState, content: Content, c: Character, discipline_id: str) -> bool:
    return c.alive and c.discipline_id == discipline_id and (
        c.position in (Position.ORDINARIUS, Position.EMERITUS) or c.id in _laureates(state))


def _award_nobel(state: GameState, content: Content, discipline_id: str) -> None:
    b = content.balance.offices
    cands = nominees(state, content, discipline_id, 10)
    if not cands:
        return
    merit = dict(cands)
    rb = content.balance.relationships
    votes: dict[str, int] = {}
    pid = state.player_character_id
    for c in state.living_characters():
        if c.id == pid or not can_nominate(state, content, c, discipline_id):
            continue
        best, best_w = None, 0.0
        for cid, m in cands:
            if cid == c.id:
                continue
            w = m * state.rng.lognormal_noise(0.3)
            if friendship(state, c.id, cid) >= rb.friend_threshold:
                w *= 1.5
            if c.id in state.characters[cid].advisor_ids:
                w *= 1.5
            if w > best_w:
                best, best_w = cid, w
        if best is not None:
            votes[best] = votes.get(best, 0) + 1
    mine = state.nobel_nominations.pop(discipline_id, None)
    if mine in merit and state.player.alive:
        votes[mine] = votes.get(mine, 0) + 1
    weights = {cid: m * (1.0 + b.nobel_nomination_weight * votes.get(cid, 0)) * state.rng.lognormal_noise(b.nobel_noise)
               for cid, m in cands}
    winner = max(sorted(weights), key=lambda cid: weights[cid])
    truth = merit_true(state, discipline_id)
    won = _laureates(state)
    alive_truth = [(cid, v) for cid, v in truth.items() if cid not in won and cid != winner and state.characters[cid].alive]
    passed = max(alive_truth, key=lambda x: (x[1], x[0]), default=None)
    passed_id = passed[0] if passed and passed[1] > b.nobel_passed_over * truth.get(winner, 0.0) else None
    state.nobels.append(NobelPrize(year=state.date.year, discipline_id=discipline_id, laureate_id=winner,
                                   nominations=votes.get(winner, 0), passed_over_true=passed_id))
    c = state.characters[winner]
    c.prestige += b.nobel_prestige
    c.money += b.nobel_money
    c.stats_true.set("respectability", c.stats_true.respectability + b.nobel_respectability)
    state.add_log(f"The Nobel Prize in {content.disciplines[discipline_id].name} for {state.date.year} goes to {c.name}.",
                  kind="office", character_ids=[winner])
    if winner == pid:
        _notify(state, f"Stockholm awards you the Nobel Prize in {content.disciplines[discipline_id].name}.")
    elif winner in _lineage_depths(state, state.lineage_root_id):
        _notify(state, f"{c.name}, of your school, receives the Nobel Prize in {content.disciplines[discipline_id].name}.")


def _open_nomination(state: GameState, content: Content) -> None:
    b = content.balance.offices
    pl = state.player
    d = pl.discipline_id
    if d not in b.nobel_disciplines or not can_nominate(state, content, pl, d):
        return
    if any(x.kind == NOBEL_NOMINATE for x in state.pending_decisions):
        return
    cands = [(cid, m) for cid, m in nominees(state, content, d, b.nobel_nominees + 1) if cid != pl.id][: b.nobel_nominees]
    if not cands:
        return
    depths = _lineage_depths(state, pl.id)
    opts = []
    for cid, m in cands:
        c = state.characters[cid]
        uni = state.universities[c.university_id].name if c.university_id else "no post"
        tag = " — of your school" if cid in depths else _relation(state, cid)
        opts.append(DecisionOption(id=cid, label=f"{c.name} ({uni}): published work ≈ {m:.1f}{tag}"))
    opts.append(DecisionOption(id=ABSTAIN, label="Nominate nobody"))
    open_decision(state, NOBEL_NOMINATE, f"Stockholm invites your nomination for next year's Nobel Prize in "
                                         f"{content.disciplines[d].name}.", opts,
                  character_id=pl.id, payload={"discipline_id": d})


@register_resolver(NOBEL_NOMINATE)
def _resolve_nominate(state: GameState, content: Content, d: Decision, option_id: str) -> None:
    disc = d.payload["discipline_id"]
    if option_id == ABSTAIN or option_id not in state.characters:
        state.nobel_nominations.pop(disc, None)
        return
    state.nobel_nominations[disc] = option_id
    others = [o.id for o in d.options if o.id not in (ABSTAIN, option_id)]
    _check_favoritism(state, content, option_id, others,
                      f"nominated {state.characters[option_id].name} for the Nobel Prize", merit=merit_true(state, disc))


# --- yearly ---------------------------------------------------------------------------------------


def year_end(state: GameState, content: Content) -> None:
    seed(state, content)
    _journals_year_end(state, content)
    _academies_year_end(state, content)
    b = content.balance.offices
    year = state.date.year
    if year >= b.nobel_start:
        for d in b.nobel_disciplines:
            _award_nobel(state, content, d)
    if year + 1 >= b.nobel_start:
        _open_nomination(state, content)
