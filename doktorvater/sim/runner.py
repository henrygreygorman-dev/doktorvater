"""Play whole games headlessly and summarize them.

The runner plays through a ``Session``, so policies see exactly what a human
player sees. Summaries are computed afterwards from the full state, which is
fine: they're for the designer, not the player.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass, field

from doktorvater.engine import CommandError, Content, ResolveDecision, SetAllocation
from doktorvater.engine.calendar import TERMS_PER_YEAR
from doktorvater.engine.model import GameState
from doktorvater.engine.session import Session
from doktorvater.engine.setup import new_game
from doktorvater.engine.systems.lineage import descendants, heir_candidates
from doktorvater.engine.systems.testing import revealed_contribution, true_share

from .policies import Policy

# A safety valve: a policy that keeps failing to clear decisions is a bug.
MAX_DECISIONS_PER_TERM = 50


@dataclass
class GameSummary:
    seed: int
    policy: str
    end_reason: str
    end_year: int
    player_death_year: int | None
    lineage_size: int
    generations: int  # characters the player played
    last_player_death_year: int | None
    lineage_alive_at_end: int
    founder_students: int
    founder_doctorates: int
    lineage_doctorates: int
    lineage_chairs_at_end: int
    lineage_appointments: int  # chairs and extraordinary professorships won by the lineage, over the game
    player_moves: int  # calls the played characters accepted
    calls_total: int  # appointments that moved a professor between universities
    outsiders_total: int  # appointments from outside the five universities
    catchup_chairs: int
    total_chairs_at_end: int
    unsound_share: float  # of all published findings
    refuted_total: int
    refuted_sound: int  # wrongly refuted
    unsound_standing: int  # unsound, never refuted
    max_refutations_one_term: int  # a proxy for cascade size
    replications_total: int
    lineage_refuted: int
    lineage_score_true: float  # true importance x soundness, weighted by depth (designer's view)
    player_prestige: float
    player_money: float
    player_findings: int
    player_published: int
    player_scooped: int
    player_sound_share: float
    player_importance_true: float
    all_findings: int
    all_published: int
    scooped_total: int
    events_logged: int  # event outcomes in the log
    shattering: int  # shattering events that took someone
    lineage_ledger_acts: int
    lineage_ledger_omissions: int
    women_doctorates: int
    baptisms: int
    player_discoveries: int  # M6: questions the player character came to know of
    equipment_levels_end: int  # across all universities
    player_equipment_bought: int
    institutes_end: int
    player_institute_petitions: int
    player_institutes_won: int
    gated_problems_solved: int  # problems that need apparatus
    paradigm_shifts: int  # M7: challengers that won the chairs
    shift_years: str  # e.g. "structure_theory:1861 field_theory:1874"
    founded_years: str  # when each challenger was (last) founded
    crank_foundings: int  # challengers founded before the strain was there (at the end of the game)
    lineage_founded: int  # challengers founded by the player's lineage
    player_converts: int  # paradigms the played characters converted to
    player_resists: int  # paradigms they were still resisting at the end
    hinge_backed: int
    hinge_blocked: int
    player_editor_years: int  # M8: years a played character edited a journal
    editorships_declined: int
    desk_decisions: int
    venue_private: int  # findings turned down everywhere
    lineage_academicians: int  # lineage members ever elected to an academy
    player_academician: int  # played characters ever elected
    prizes_posed: int
    prizes_lineage: int  # won (solution or essay) by the lineage
    nobels_lineage: int
    favors: int  # favoritism posterity records
    played_published: int = 0  # 10, Phase 0.3: published findings by any character the player played
    # 10, Phase 0.4: the squeeze, over the terms the player played (0 when no trace was kept)
    terms_played: int = 0
    terms_in_debt: int = 0
    terms_setback: int = 0  # the played character was scooped or had a finding refuted
    terms_no_heir: int = 0  # no living descendant eligible as heir (lost students don't count)
    squeeze_share: float = 0.0  # share of terms with two or more of those at once
    appointment_prompts: int = 0  # 10, Phase 0.1: lobbying decisions the player was asked
    decisions_median: float = 0.0  # D1.5: real choices per term played (shattering screens and notices aside)
    decisions_p90: float = 0.0
    decision_kinds: str = ""  # e.g. "event:120 appointment:40"
    # D1/D2 (12)
    eminent_with_standing: float = 0.0  # living professors of prestige 150+: share with clear standing (|10|+) with 2+ factions
    public_declarations: int = 0  # times a public declaration was put about (hot currents)
    encounters_played: int = 0  # encounters the played characters had
    patrons_player: int = 0  # times a patron took up a played character
    patrons_all: int = 0
    # D3 (12)
    attacks: int = 0  # public attacks in print
    attacks_per_field_decade: float = 0.0
    attacks_persuaded: float = 0.0  # share
    grudge_share: float = 0.0  # share of attacks driven by hostility and poor judgment (cascades excluded)
    cascade_attacks: int = 0
    streits: int = 0
    supports: int = 0
    player_attacks: int = 0
    player_supports: int = 0
    player_attack_net: float = 0.0  # prestige the played characters' attacks brought them, net (vindication included)
    sat_omissions: int = 0  # the player sat on a clear failure in important work
    rehabilitated: int = 0
    # D4 (12)
    schools: int = 0  # schools with two or more members ever
    schools_extinct_share: float = 0.0
    school_max: int = 0
    school_median: float = 0.0
    big_schools_with_cadet: float = 0.0  # share of schools of 10+ members with a cadet school
    cadets: int = 0
    cadets_hostile: int = 0
    apostates: int = 0
    revivals: int = 0
    player_school_members: int = 0
    # D5 (12)
    touches: int = 0  # the player's interactions by tier, over the game
    engages: int = 0
    invests: int = 0
    dyad_events: int = 0  # advising events (hook dyad) that reached the player
    dyad_per_student: float = 0.0  # ... per doctoral student the played characters advised
    bond_events: int = 0
    chain_events: int = 0
    trips: int = 0  # digs and expeditions, world-wide
    trip_deaths_share: float = 0.0
    trip_gain_fit: float = 0.0  # mean prestige gained over a trip and three years, leads who suit the rough trips
    trip_gain_unfit: float = 0.0  # ... leads who don't
    trip_yield_fit: float = 0.0  # finds and windfalls per term away, leads who suit the rough trips
    trip_yield_unfit: float = 0.0
    trip_yield_spread: float = 0.0  # standard deviation of finds and windfalls per trip
    # D6 (12)
    chairs_natural_history: int = 0  # ordinarii at the end, by discipline
    chairs_philosophy: int = 0
    chairs_political_economy: int = 0
    chairs_engineering: int = 0
    chairs_smallest_share: float = 0.0  # the emptiest discipline's share of ordinarii, against its share of chairs at the start
    collection_levels: int = 0  # summed over universities, at the end
    collection_fires: int = 0
    collection_gifts: int = 0
    systems: int = 0  # published philosophical systems
    system_fashion: int = 0  # times a system became the fashion of the day
    system_fall: int = 0  # ... went out of favor
    system_return: int = 0  # ... came back
    commission_seats: int = 0
    th_doctorates: int = 0  # doctorates completed at a Technische Hochschule (from 1899)
    # 12, D7: campaigns and the German-speaking world
    campaign_touched_share: float = 0.0  # steps taken / academic-years in scope
    campaign_warnings: int = 0
    campaign_investigations: int = 0
    campaign_dismissals: int = 0
    campaign_refuge: int = 0
    campaign_refuge_1830_50s: int = 0  # moves to a refuge in the 1830s-1850s
    campaign_complied: int = 0
    kk_touched_share: float = 0.0  # Catholic academics in Prussia, 1871-78: steps / academic-years
    player_campaign_events: int = 0
    abroad_ordinarii: int = 0  # full professors at the end in Zurich, Basel, Vienna, Prague, Pest
    # 10, M9: stress
    terms_stress_level: tuple[int, int, int, int] = (0, 0, 0, 0)  # terms the played character spent at each level
    player_episodes: int = 0
    work_months_lost: float = 0.0  # share of the played characters' work-months stress took
    coping_share: float = 0.0  # long-lived professors (ordinarius, lived to 60) who took up a coping trait
    npc_episodes: int = 0
    interactions_done: int = 0
    # 10, M10: a wider world
    home_field_chairs: int = 0  # chairs in the founder's field at the end
    home_field_lineage_share: float = 0.0  # of those, held by the lineage
    nobels_total: int = 0
    doctors_left_5y: float = 0.0  # of doctors who took the degree in the game: left the universities within 5 years
    careers_end: int = 0  # living people in careers outside the universities
    called_back: int = 0  # people appointed after they had left for a career
    schools_named: int = 0
    contracts_signed: int = 0
    women_in_careers: int = 0
    living_end: int = 0


@dataclass
class Trace:
    """Per-term readings taken while a game is played (the squeeze metric, 10 Phase 0.4)."""

    terms: int = 0
    in_debt: int = 0
    setback: int = 0
    no_heir: int = 0
    squeezed: int = 0
    appointment_prompts: int = 0
    decisions: list[int] = field(default_factory=list)  # D1.5: real choices (two or more options) per term played
    kinds: dict[str, int] = field(default_factory=dict)
    _term_decisions: int = 0
    stress_levels: list[int] = field(default_factory=lambda: [0, 0, 0, 0])
    episodes: int = 0
    months_full: float = 0.0
    months_lost: float = 0.0
    _seen: dict[str, int] = field(default_factory=dict)
    _in_episode: set[str] = field(default_factory=set)

    def record(self, state: GameState, content: Content) -> None:
        p = state.player
        if not p.alive or state.game_over is not None:
            return
        mine = [f for f in state.findings.values() if any(a.character_id == p.id for a in f.authors)]
        hits = sum(f.scooped for f in mine) + sum(f.refuted for f in mine)
        prev = self._seen.get(p.id)  # None on a character's first term as the player: nothing to compare yet
        setback = prev is not None and hits > prev
        self._seen[p.id] = hits
        debt = p.money < 0
        no_heir = not any(h.eligible and not h.lost_student for h in heir_candidates(state, content))
        self.terms += 1
        self.decisions.append(self._term_decisions)
        self._term_decisions = 0
        self.in_debt += debt
        self.setback += setback
        self.no_heir += no_heir
        self.squeezed += (debt + setback + no_heir) >= 2
        from doktorvater.engine.systems import stress

        self.stress_levels[stress.level(content, p)] += 1
        ep = stress.in_episode(state, p)
        if ep and p.id not in self._in_episode:
            self.episodes += 1
            self._in_episode.add(p.id)
        elif not ep:
            self._in_episode.discard(p.id)
        mult = stress.work_multiplier(content, p, state.date.index)
        self.months_full += 1.0
        self.months_lost += 1.0 - mult


def play_game(content: Content, seed: int, policy: Policy, max_terms: int | None = None,
              trace: Trace | None = None, state: GameState | None = None) -> GameState:
    """Play a game with a policy. ``state``: carry on from there (a bookmark start) instead of a new game."""
    state = state if state is not None else new_game(content, seed)
    session = Session(content, state)
    terms = 0
    while state.game_over is None and (max_terms is None or terms < max_terms):
        for _ in range(MAX_DECISIONS_PER_TERM):
            if not state.pending_decisions:
                break
            pending = state.pending_decisions[0]
            if trace is not None and pending.kind == "appointment":
                trace.appointment_prompts += 1
            only = [o.id for o in pending.options if o.enabled]
            if trace is not None and len(only) > 1 and pending.kind != "shattering":
                trace._term_decisions += 1
                trace.kinds[pending.kind] = trace.kinds.get(pending.kind, 0) + 1
            if len(only) == 1:  # a notice: nothing to decide, so no need to build a view
                session.command(ResolveDecision(decision_id=pending.id, option_id=only[0]))
                continue
            view = session.view(log_tail=0, programs=False)
            decision = view.pending_decisions[0]
            session.command(ResolveDecision(decision_id=decision.id, option_id=policy.decide(view, decision)))
        else:
            raise RuntimeError(f"policy {policy.name} could not clear decisions at {state.date}")
        if state.game_over is not None:
            break
        view = session.view(log_tail=0, programs=False)
        for cmd in policy.commands(view):
            try:
                session.command(cmd)
            except CommandError:
                pass  # e.g. retiring with nobody willing to carry on: the policy just keeps working
        alloc = policy.choose_allocation(view)
        if alloc is not None:
            session.command(SetAllocation(allocation=alloc))
        if state.pending_decisions:
            continue
        session.advance(1)
        terms += 1
        if trace is not None:
            trace.record(state, content)
    return state


def summarize(state: GameState, content: Content, policy: Policy, trace: Trace | None = None) -> GameSummary:
    player_id = state.lineage_root_id
    root = state.characters[player_id]
    tree = descendants(state, player_id)
    lineage = [state.characters[e.character_id] for e in tree]
    depth = {e.character_id: e.depth for e in tree}
    true_contrib: dict[str, float] = {}
    for f in state.findings.values():
        for a in f.authors:
            true_contrib[a.character_id] = true_contrib.get(a.character_id, 0.0) + revealed_contribution(f, true_share(a))
    published_all = [f for f in state.findings.values() if f.published]
    appointments = state.appointment_record
    played = set(state.player_history)
    refutation_terms = Counter(f.refuted_term for f in published_all if f.refuted)
    weights = content.balance.prestige.lineage_weights
    lineage_score = sum(v * weights[min(depth[cid], len(weights) - 1)] for cid, v in true_contrib.items() if cid in depth)
    founder_students = [c for c in state.characters.values() if player_id in c.advisor_ids]
    last = state.characters[state.player_history[-1]] if state.player_history else root
    mine = [f for f in state.findings.values() if any(a.character_id == player_id for a in f.authors)]
    published = [f for f in mine if f.published]
    return GameSummary(
        seed=state.seed,
        policy=policy.name,
        end_reason=state.game_over.reason if state.game_over else "unfinished",
        end_year=state.date.year,
        player_death_year=root.death_year,
        lineage_size=len(lineage),
        generations=len(state.player_history),
        last_player_death_year=last.death_year,
        lineage_alive_at_end=sum(1 for c in lineage if c.alive),
        founder_students=len(founder_students),
        founder_doctorates=sum(1 for c in founder_students if c.doctorate_term is not None),
        lineage_doctorates=sum(1 for c in lineage if c.doctorate_term is not None),
        lineage_chairs_at_end=sum(1 for c in lineage if c.alive and c.position.value == "ordinarius"),
        lineage_appointments=sum(1 for a in appointments if a.character_id in depth),
        player_moves=sum(1 for a in appointments if a.from_university_id and a.character_id in played),
        calls_total=sum(1 for a in appointments if a.from_university_id),
        outsiders_total=sum(1 for a in appointments if a.outside),
        catchup_chairs=sum(1 for e in state.log if e.kind == "institution" and e.text.startswith("Not to fall behind")),
        lineage_score_true=round(lineage_score, 2),
        total_chairs_at_end=sum(len(u.chairs) for u in state.universities.values()),
        unsound_share=round(sum(not f.sound_true for f in published_all) / len(published_all), 3) if published_all else 0.0,
        refuted_total=sum(f.refuted for f in published_all),
        refuted_sound=sum(f.refuted and f.sound_true for f in published_all),
        unsound_standing=sum(not f.refuted and not f.sound_true for f in published_all),
        max_refutations_one_term=max(refutation_terms.values(), default=0),
        replications_total=sum(len(f.replications) for f in published_all),
        lineage_refuted=sum(f.refuted for f in published_all if any(a.character_id in depth for a in f.authors)),
        player_prestige=round(root.prestige, 1),
        player_money=round(root.money, 0),
        player_findings=len(mine),
        player_published=len(published),
        player_scooped=sum(f.scooped for f in mine),
        player_sound_share=round(sum(f.sound_true for f in published) / len(published), 3) if published else 0.0,
        player_importance_true=round(sum(f.importance_true for f in published), 2),
        all_findings=len(state.findings),
        all_published=sum(f.published for f in state.findings.values()),
        scooped_total=sum(f.scooped for f in state.findings.values()),
        events_logged=sum(1 for e in state.log if e.kind == "event"),
        shattering=sum(1 for k in state.event_history if k in content.events and content.events[k].shattering),
        lineage_ledger_acts=sum(1 for e in state.ledger if e.character_id in depth and e.kind in ("act", "knowing_contribution")),
        lineage_ledger_omissions=sum(1 for e in state.ledger if e.character_id in depth and e.kind == "omission"),
        women_doctorates=sum(1 for c in state.characters.values() if c.sex == "female" and c.doctorate_term is not None),
        baptisms=sum(1 for e in state.log if " is baptized" in e.text),
        player_discoveries=sum(1 for e in state.log if e.kind == "discovery"),
        equipment_levels_end=sum(sum(u.equipment.values()) for u in state.universities.values()),
        player_equipment_bought=sum(1 for e in state.log if "out of their own pocket" in e.text),
        institutes_end=sum(len(u.institutes) for u in state.universities.values()),
        player_institute_petitions=sum(1 for e in state.log if ("petition for a " in e.text or "at the petition of" in e.text) and e.kind in ("petition", "institution")),
        player_institutes_won=sum(1 for e in state.log if "at the petition of" in e.text),
        gated_problems_solved=sum(1 for p in state.problems.values() if p.min_equipment and p.closed),
        paradigm_shifts=sum(1 for ps in state.paradigms.values() if ps.status == "adopted"),
        shift_years=" ".join(f"{k}:{ps.adopted_term // TERMS_PER_YEAR}" for k, ps in sorted(state.paradigms.items())
                             if ps.adopted_term is not None),
        founded_years=" ".join(f"{k}:{ps.founded_term // TERMS_PER_YEAR}" for k, ps in sorted(state.paradigms.items())
                               if ps.founded_term is not None),
        crank_foundings=sum(1 for ps in state.paradigms.values() if ps.crank),
        lineage_founded=sum(1 for ps in state.paradigms.values() if ps.founder_id in depth),
        player_converts=sum(1 for ps in state.paradigms.values() if any(ps.stances.get(c) == "converts" or c in ps.converted_at
                                                                         for c in state.player_history)),
        player_resists=sum(1 for ps in state.paradigms.values() if any(ps.stances.get(c) == "resists" for c in state.player_history)),
        hinge_backed=sum(1 for e in state.log if e.kind == "paradigm" and " backs " in e.text),
        hinge_blocked=sum(1 for e in state.log if e.kind == "paradigm" and ("sets “" in e.text or "without" in e.text)),
        player_editor_years=sum((t.to_year or state.date.year) - t.from_year for js in state.journals.values()
                                for t in js.editors if t.character_id in state.player_history),
        editorships_declined=sum(1 for f in state.event_flags if f.startswith("editor_declined:")),
        desk_decisions=sum(sum(js.desk.values()) for js in state.journals.values()),
        venue_private=sum(1 for f in state.findings.values() if f.venue_kind == "private"),
        lineage_academicians=sum(1 for a in state.academies.values() for c in a.elected if c in depth),
        player_academician=sum(1 for a in state.academies.values() for c in a.elected if c in state.player_history),
        prizes_posed=len(state.prize_questions),
        prizes_lineage=sum(1 for q in state.prize_questions if any(w in depth for w in q.winner_ids)),
        nobels_lineage=sum(1 for n in state.nobels if n.laureate_id in depth),
        favors=len(state.favors),
        played_published=sum(1 for f in published_all if any(a.character_id in played for a in f.authors)),
        terms_played=trace.terms if trace else 0,
        terms_in_debt=trace.in_debt if trace else 0,
        terms_setback=trace.setback if trace else 0,
        terms_no_heir=trace.no_heir if trace else 0,
        squeeze_share=round(trace.squeezed / trace.terms, 3) if trace and trace.terms else 0.0,
        appointment_prompts=trace.appointment_prompts if trace else 0,
        **_d1(state, content),
        decisions_median=_quantile(trace.decisions, 0.5) if trace else 0.0,
        decisions_p90=_quantile(trace.decisions, 0.9) if trace else 0.0,
        decision_kinds=" ".join(f"{k}:{v}" for k, v in sorted(trace.kinds.items(), key=lambda kv: -kv[1])) if trace else "",
        terms_stress_level=tuple(trace.stress_levels) if trace else (0, 0, 0, 0),  # type: ignore[arg-type]
        player_episodes=trace.episodes if trace else 0,
        work_months_lost=round(trace.months_lost / trace.months_full, 3) if trace and trace.months_full else 0.0,
        coping_share=_coping_share(state),
        npc_episodes=sum(1 for e in state.log if e.kind == "stress" and "withdraws from work" in e.text),
        interactions_done=sum(1 for e in state.log if e.kind == "interaction"),
        **_m10(state, content, set(depth)),
    )


def _m10(state: GameState, content: Content, lineage: set[str]) -> dict[str, object]:
    home = state.characters[state.lineage_root_id].discipline_id
    chairs = [ch for u in state.universities.values() for ch in u.chairs if ch.discipline_id == home]
    held = sum(1 for ch in chairs if ch.holder_id is not None and ch.holder_id in lineage)
    start = content.scenario.start_year * 3
    window = 15  # terms: five years
    doctors = [c for c in state.characters.values()
               if c.doctorate_term is not None and start <= c.doctorate_term <= state.date.index - window]
    left = sum(1 for c in doctors
               if (c.career_term is not None and c.career_term - c.doctorate_term <= window)
               or (c.left_academia_term is not None and c.left_academia_term - c.doctorate_term <= window))
    called = len({r.character_id for r in state.appointment_record
                  if (c := state.characters.get(r.character_id)) is not None and c.career_term is not None
                  and r.term > c.career_term})
    living = state.living_characters()
    return dict(
        home_field_chairs=len(chairs),
        home_field_lineage_share=round(held / len(chairs), 3) if chairs else 0.0,
        nobels_total=len(state.nobels),
        doctors_left_5y=round(left / len(doctors), 3) if doctors else 0.0,
        careers_end=sum(1 for c in living if c.career_id is not None),
        called_back=called,
        schools_named=len(state.schools),
        contracts_signed=sum(1 for e in state.log if e.kind == "career" and "signs a contract" in e.text),
        women_in_careers=sum(1 for c in state.characters.values() if c.sex == "female" and c.career_term is not None),
        living_end=len(living),
    )


def _d1(state: GameState, content: Content) -> dict[str, object]:
    played = set(state.player_history)
    emin = [c for c in state.living_characters() if c.prestige >= 150 and c.position.value in ("ordinarius", "emeritus")]
    clear = [c for c in emin if sum(1 for v in c.public_rep.values() if abs(v) >= 10) >= 2]
    return dict(
        eminent_with_standing=round(len(clear) / len(emin), 3) if emin else 0.0,
        public_declarations=sum(1 for e in state.log if e.text.startswith("A public declaration")),
        encounters_played=sum(1 for k in state.event_history if k.startswith("enc_") and k.split(":")[-1] in played),
        patrons_player=sum(1 for e in state.log if e.kind == "patron" and " takes up " in e.text
                           and any(cid in played for cid in e.character_ids)),
        patrons_all=sum(1 for e in state.log if e.kind == "patron" and " takes up " in e.text),
        **_d3(state, content, played),
        **_d4(state),
        **_d5(state, content, played),
        **_d6(state, content),
        **_d7(state, content),
    )


def _d7(state: GameState, content: Content) -> dict[str, object]:
    from ..engine.model import Position

    tc = state.tier_counts
    abroad = {uid for uid, u in content.universities.items()
              if content.polities[u.state].bloc != "german_states"}
    return dict(
        campaign_touched_share=round(tc.get("campaign_touched", 0) / max(1, tc.get("campaign_inscope", 0)), 3),
        campaign_warnings=tc.get("campaign_warnings", 0), campaign_investigations=tc.get("campaign_investigations", 0),
        campaign_dismissals=tc.get("campaign_dismissals", 0), campaign_refuge=tc.get("campaign_refuge", 0),
        campaign_refuge_1830_50s=sum(tc.get(f"campaign_refuge_{d}s", 0) for d in (1830, 1840, 1850)),
        campaign_complied=tc.get("campaign_complied", 0),
        kk_touched_share=round(tc.get("kk_touched", 0) / max(1, tc.get("kk_inscope", 0)), 3),
        player_campaign_events=tc.get("campaign_events", 0),
        abroad_ordinarii=sum(1 for c in state.living_characters()
                             if c.position == Position.ORDINARIUS and c.university_id in abroad),
    )


def _d6(state: GameState, content: Content) -> dict[str, object]:
    from collections import Counter

    from ..engine.model import Position

    ords = Counter(c.discipline_id for c in state.living_characters() if c.position == Position.ORDINARIUS)
    total = sum(ords.values()) or 1
    seats: Counter[str] = Counter()
    for u in content.universities.values():
        if u.founded is None:
            seats.update(u.chairs)
    seat_total = sum(seats.values()) or 1
    shares = [ords.get(d, 0) / total / (seats[d] / seat_total) for d in seats if seats[d]]
    tc = state.tier_counts
    kind = content.fields.collections.kind
    th = {u.id for u in content.universities.values() if u.kind == "technische_hochschule"}
    return dict(
        chairs_natural_history=ords.get("natural_history", 0), chairs_philosophy=ords.get("philosophy", 0),
        chairs_political_economy=ords.get("political_economy", 0), chairs_engineering=ords.get("engineering", 0),
        chairs_smallest_share=round(min(shares), 2) if shares else 0.0,
        collection_levels=sum(u.equipment.get(kind, 0) for u in state.universities.values()),
        collection_fires=tc.get("collection_fires", 0), collection_gifts=tc.get("collection_gifts", 0),
        systems=sum(1 for f in state.findings.values() if f.type == "system" and f.published),
        system_fashion=tc.get("system_fashion", 0), system_fall=tc.get("system_fall", 0),
        system_return=tc.get("system_return", 0), commission_seats=tc.get("commission_seats", 0),
        th_doctorates=sum(1 for c in state.characters.values() if c.doctorate_term is not None
                          and c.doctorate_term >= 3 * content.fields.technical.doctorates_from and any(getattr(state.characters.get(a), "university_id", None) in th for a in c.advisor_ids))
        if th else 0,
    )


def _d5(state: GameState, content: Content, played: set[str]) -> dict[str, object]:
    hits = {h: state.tier_counts.get(h, 0) for h in ("dyad", "bond", "chain")}
    students = sum(1 for c in state.characters.values() if set(c.advisor_ids) & played)
    done = [t for t in state.trips if t.end is not None]
    gains_fit = [t.prestige_after - t.prestige_before for t in done if t.prestige_after is not None and not t.died and t.fit > 1.05]
    gains_unfit = [t.prestige_after - t.prestige_before for t in done if t.prestige_after is not None and not t.died and t.fit < 0.95]
    def yields(sel):  # type: ignore[no-untyped-def]
        ys = [(t.finds + t.windfalls) / max(1, t.end - t.start + 1) for t in done if sel(t)]
        return round(sum(ys) / len(ys), 3) if ys else 0.0

    per_trip = [t.finds + t.windfalls for t in done]
    mean = sum(per_trip) / len(per_trip) if per_trip else 0.0
    spread = (sum((x - mean) ** 2 for x in per_trip) / len(per_trip)) ** 0.5 if per_trip else 0.0
    tc = state.tier_counts
    return dict(
        touches=tc.get("touch", 0), engages=tc.get("engage", 0), invests=tc.get("invest", 0),
        dyad_events=hits["dyad"], dyad_per_student=round(hits["dyad"] / students, 3) if students else 0.0,
        bond_events=hits["bond"], chain_events=hits["chain"],
        trips=len(state.trips),
        trip_deaths_share=round(sum(t.died for t in done) / len(done), 3) if done else 0.0,
        trip_gain_fit=round(sum(gains_fit) / len(gains_fit), 1) if gains_fit else 0.0,
        trip_gain_unfit=round(sum(gains_unfit) / len(gains_unfit), 1) if gains_unfit else 0.0,
        trip_yield_fit=yields(lambda t: t.fit > 1.05), trip_yield_unfit=yields(lambda t: t.fit < 0.95),
        trip_yield_spread=round(spread, 2),
    )


def _d4(state: GameState) -> dict[str, object]:
    sc = [s for s in state.school_units.values() if len(s.member_ids) >= 2 or s.parent_id]
    sizes = sorted(len(s.member_ids) for s in sc)
    big = [s for s in sc if len(s.member_ids) >= 10]
    parents = {s.parent_id for s in state.school_units.values() if s.parent_id}
    mine = state.school_units.get(state.characters[state.lineage_root_id].school_id or "")
    return dict(
        schools=len(sc),
        schools_extinct_share=round(sum(s.status == "extinct" for s in sc) / len(sc), 3) if sc else 0.0,
        school_max=sizes[-1] if sizes else 0,
        school_median=_quantile(sizes, 0.5) if sizes else 0.0,
        big_schools_with_cadet=round(sum(s.id in parents for s in big) / len(big), 3) if big else 0.0,
        cadets=sum(1 for s in state.school_units.values() if s.parent_id),
        cadets_hostile=sum(1 for s in state.school_units.values() if s.relation in ("hostile", "apostate")),
        apostates=sum(1 for s in state.school_units.values() if s.relation == "apostate"),
        revivals=sum(1 for s in state.school_units.values() if s.revived_term is not None),
        player_school_members=len(mine.member_ids) if mine else 0,
    )


def _d3(state: GameState, content: Content, played: set[str]) -> dict[str, object]:
    at = state.attacks
    plain = [a for a in at if not a.cascade]
    decades = max(1.0, (state.date.year - 1810) / 10)
    fields = max(1, len(content.disciplines))
    return dict(
        attacks=len(at),
        attacks_per_field_decade=round(len(at) / decades / fields, 3),
        attacks_persuaded=round(sum(a.persuaded for a in at) / len(at), 3) if at else 0.0,
        grudge_share=round(sum(a.grudge for a in plain) / len(plain), 3) if plain else 0.0,
        cascade_attacks=sum(a.cascade for a in at),
        streits=sum(1 for e in state.log if e.kind == "streit" and "begins" in e.text),
        supports=sum(len(f.supporters) for f in state.findings.values()),
        player_attacks=sum(1 for a in at if a.attacker_id in played),
        player_attack_net=round(sum(a.prestige_delta for a in at if a.attacker_id in played), 1),
        player_supports=sum(1 for f in state.findings.values() for c in f.supporters if c in played),
        sat_omissions=sum(1 for e in state.ledger if e.source_event_id == "sat_on_reading"),
        rehabilitated=sum(1 for f in state.findings.values() if f.rehabilitated),
    )


def _quantile(xs: list[int], q: float) -> float:
    if not xs:
        return 0.0
    s = sorted(xs)
    return float(s[min(len(s) - 1, int(q * len(s)))])


def _coping_share(state: GameState) -> float:
    profs = {r.character_id for r in state.appointment_record if r.rank == "ordinarius"}
    long_lived = [c for cid in profs if (c := state.characters[cid]).age(c.death_year or state.date.year) >= 60]
    if not long_lived:
        return 0.0
    return round(sum(1 for c in long_lived if any(m.startswith("coping:") for m in c.marks)) / len(long_lived), 3)


def summary_row(s: GameSummary) -> dict[str, object]:
    return asdict(s)
