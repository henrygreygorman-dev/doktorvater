"""Automated player policies for headless simulation.

A policy sees only the ``PlayerView``, exactly like a human player, and acts
only through commands. Policies are deliberately simple; they exist to
explore the balance space (docs/08, "Balance testing").
"""

from __future__ import annotations

import re

from doktorvater.engine.commands import (
    DeclareStance,
    AssignStudentProblem, BuyEquipment, ChooseProblem, Command, InviteCollaborator, PetitionInstitute, PublishFinding,
    QueueInteraction, Retire, SetAdvisingStyle, SetAdvisingWeight, SetCircle, StartFieldwork, StartReplication,
)
from doktorvater.engine.model import ActionType, Decision
from doktorvater.engine.systems.collaboration import COLLAB_INVITE, CREDIT_SPLIT
from doktorvater.engine.systems.offices import ABSTAIN, ACADEMY_VOTE, EDITOR_DESK, EDITOR_OFFER, NOBEL_NOMINATE, PRIZE_JUDGE
from doktorvater.engine.systems.paradigms import HINGE_STUDENT, STANCE
from doktorvater.engine.systems.research import CHOOSE_PROBLEM, PUBLISH_OR_HOLD, READ_OPTION
from doktorvater.engine.systems.appointments import ACCEPT, APPOINTMENT, CALL, DECLINE, STAY_OUT
from doktorvater.engine.systems.events import EVENT, SEEN, SHATTERING
from doktorvater.engine.systems.students import DONE_OPTION, PETITION_PREFIX, RECRUIT
from doktorvater.engine.systems.doubt import ATTACKED, LETTER, READING
from doktorvater.engine.systems.succession import NOT_YET, SUCCESSION
from doktorvater.engine.view import PlayerView

A = ActionType


def _normalized(alloc: dict[ActionType, float]) -> dict[ActionType, float]:
    total = sum(alloc.values())
    return {a: alloc.get(a, 0.0) / total for a in ActionType}


def _with_floor(alloc: dict[ActionType, float], floor: float) -> dict[ActionType, float]:
    """Raise research and reading to ``floor`` together, taking the difference evenly from everything else."""
    bench = alloc[A.RESEARCH] + alloc[A.READ]
    if floor <= 0 or bench >= floor - 1e-9:
        return alloc
    rest = 1.0 - bench
    need = floor - bench
    out = {a: v * (1.0 - need / rest) for a, v in alloc.items() if a not in (A.RESEARCH, A.READ)}
    research_share = alloc[A.RESEARCH] / bench if bench > 0 else 1.0
    out[A.RESEARCH] = floor * research_share
    out[A.READ] = floor * (1.0 - research_share)
    return {a: out.get(a, 0.0) for a in ActionType}


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * max(0.0, min(1.0, t))


class Policy:
    name = "base"
    allocation: dict[ActionType, float] = {
        A.RESEARCH: 0.55,
        A.READ: 0.05,
        A.ADVISE: 0.1,
        A.LECTURE: 0.1,
        A.FUNDRAISE: 0.05,
        A.CULTIVATE: 0.05,
        A.CORRESPOND: 0.05,
        A.ADMINISTRATION: 0.05,
    }
    hold_terms = 0  # how long to hold a finished result before publishing
    max_students = 3  # recruit up to this many current students
    min_signal = 0.0  # only take candidates whose average signalled Insight+Rigor is at least this
    retire_age: int | None = 70  # retire (if an heir is willing) at this age
    replicate_every: int | None = None  # start a replication every this many terms (if none in progress)
    doubts_only = True  # D3: replicate only what you have a reason to doubt
    on_reading = "sit"  # D3: sit | support_strong (support a strong reading, sit otherwise) | attack (whenever allowed)
    on_attacked = "ignore"  # D3: concede | reply | patch | counter | ignore
    on_letter = "reply"
    on_cadet = "let_be"  # D4.3: a student founds a hostile school  # D3: concede | patch | reply | dig_in
    lobby_with_name = False  # also spend prestige when backing your lineage for a chair
    lobby_min_mana = 5.0  # favor + influence saved before lobbying at all
    accept_calls = True

    def lobby(self, view: PlayerView, decision: Decision) -> str:
        """Back the best-placed member of your lineage (options come sorted by standing), or stay out."""
        mine = {n.id for n in view.lineage}
        if view.player.favor + view.player.influence < self.lobby_min_mana:
            return STAY_OUT  # save up for a vacancy that matters
        prefix = "name:" if self.lobby_with_name else "favor:"
        for o in decision.options:
            if o.enabled and o.id.startswith(prefix) and o.id.split(":", 1)[1] in mine:
                return o.id
        return STAY_OUT

    research_floor = 0.0  # research + reading never fall below this share (10, Phase 0.3)

    def target_allocation(self, view: PlayerView) -> dict[ActionType, float]:
        """The allocation this policy wants now (by default, fixed)."""
        return dict(self.allocation)

    def choose_allocation(self, view: PlayerView) -> dict[ActionType, float] | None:
        """Return a new standing allocation, or None to keep the current one."""
        target = _with_floor(_normalized(self.target_allocation(view)), self.research_floor)
        current = view.player.allocation
        if any(abs(current.get(a, 0.0) - target[a]) > 1e-6 for a in ActionType):
            return target
        return None

    def decide(self, view: PlayerView, decision: Decision) -> str:
        if decision.kind == CHOOSE_PROBLEM:
            return self.choose_problem(view, decision)
        if decision.kind == PUBLISH_OR_HOLD:
            if any(o.id == "rework" for o in decision.options):
                return "rework"  # D3.10: an error caught in one's own work
            return "hold" if self.hold_terms > 0 else "publish"
        if decision.kind == CREDIT_SPLIT:
            return self.split_credit(view, decision)
        if decision.kind == "cadet_split":  # D4.3
            return self.on_cadet
        if decision.kind == COLLAB_INVITE:
            return "accept" if self.accept_invitations else "decline"
        if decision.kind == STANCE:
            return "converts" if self.convert_at is not None and self.convert_at <= 0 else "waits"
        if decision.kind == HINGE_STUDENT:
            return "back" if self.back_students else "block"
        if decision.kind == EDITOR_OFFER:
            return "accept" if self.accept_editorship else "decline"
        if decision.kind == EDITOR_DESK:
            return self.desk
        if decision.kind in (ACADEMY_VOTE, PRIZE_JUDGE, NOBEL_NOMINATE):
            return self.vote(decision)
        if decision.kind == RECRUIT:
            return self.recruit(view, decision)
        if decision.kind == SUCCESSION:
            return self.choose_heir(view, decision)
        if decision.kind == APPOINTMENT:
            return self.lobby(view, decision)
        if decision.kind == CALL:
            better = decision.payload.get("better", [True])  # (the best call is listed first)
            return ACCEPT if self.accept_calls and better and better[0] else DECLINE
        if decision.kind == SHATTERING:
            return SEEN
        if decision.kind == READING:
            return self.reading(decision)
        if decision.kind == ATTACKED:
            return self.on_attacked
        if decision.kind == LETTER:
            return self.on_letter
        if decision.kind == EVENT:
            # Answer as the player character's own temperament would.
            suggested = decision.payload.get("npc_choice")
            if suggested and any(o.id == suggested and o.enabled for o in decision.options):
                return suggested
        return next(o.id for o in decision.options if o.enabled)

    def reading(self, decision: Decision) -> str:
        enabled = {o.id for o in decision.options if o.enabled}
        if self.on_reading == "support_strong" and "strongly supports" in decision.prompt:
            return "support"
        strong_against = "strongly against" in decision.prompt
        weak = "inconclusive" in decision.prompt or "leans against" in decision.prompt
        if self.on_reading == "attack" and "attack_full" in enabled and weak:
            return "attack_full"  # the polemicist: attacks on weak readings
        if self.on_reading == "critic" and "attack_full" in enabled and strong_against:
            return "attack_full"  # the critic: only on a strong reading against
        return "sit"

    def vote(self, decision: Decision) -> str:
        """Academy votes, prize judging and Nobel nominations: the school first if favoring it, else the best shown."""
        opts = [o for o in decision.options if o.enabled and o.id != ABSTAIN]
        if not opts:
            return ABSTAIN
        if self.favor_school:
            mine = [o for o in opts if "of your school" in o.label]
            if mine:
                return mine[0].id
        if decision.kind == PRIZE_JUDGE:  # the essay that looks furthest along
            def seen(o) -> int:
                m = re.search(r"perhaps (\d+)%", o.label)
                return int(m.group(1)) if m else 0
            return max(opts, key=seen).id
        return opts[0].id  # slates and nominees come best-placed first

    @staticmethod
    def signal(view: PlayerView, candidate_id: str) -> float:
        c = next(c for c in view.candidates if c.id == candidate_id)
        return (c.exam["insight"] + c.letter["insight"] + c.exam["rigor"] + c.letter["rigor"]) / 4

    def split_credit(self, view: PlayerView, decision: Decision) -> str:
        return self.credit_split

    def student_cap(self, view: PlayerView) -> int:
        """How many current students this policy wants."""
        return self.max_students

    def recruit(self, view: PlayerView, decision: Decision) -> str:
        if len(view.students) >= self.student_cap(view):
            return DONE_OPTION
        # Policies don't petition for auditors; they take whom the rules let them.
        ids = [o.id for o in decision.options if o.enabled and o.id != DONE_OPTION and not o.id.startswith(PETITION_PREFIX)]
        if not ids:
            return DONE_OPTION
        best = max(ids, key=lambda cid: self.signal(view, cid))
        return best if self.signal(view, best) >= self.min_signal else DONE_OPTION

    def choose_heir(self, view: PlayerView, decision: Decision) -> str:
        """The eligible heir with the best estimated Insight + Rigor."""
        ids = [o.id for o in decision.options if o.enabled and o.id != NOT_YET]
        if not ids:
            return NOT_YET

        def score(cid: str) -> float:
            est = view.characters[cid].estimates
            return sum(est[s].mean for s in ("insight", "rigor") if s in est) + view.characters[cid].prestige / 20

        return max(ids, key=score)

    @staticmethod
    def problem_score(p) -> float:  # type: ignore[no-untyped-def]
        """Importance per research-month, preferring problems nobody else is known to be on. A problem that needs
        fieldwork the player can't set out for now scores nothing (M11)."""
        if p.fieldwork and p.fieldwork_blocked:
            return 0.0
        months = p.player_months_left or 1e9
        return p.importance_estimate / (1.0 + months / 12.0) / (1.0 + len(p.rumors))

    def choose_problem(self, view: PlayerView, decision: Decision) -> str:
        best, best_score = READ_OPTION, 0.0
        for o in decision.options:
            p = view.problems.get(o.id)
            if p is None or not o.enabled:
                continue
            score = self.problem_score(p)
            if score > best_score:
                best, best_score = o.id, score
        return best

    def fieldwork(self, view: PlayerView) -> list[Command]:  # type: ignore[valid-type]
        """Set out (alone) for a current problem that needs the field; drop it for the best other if they can't."""
        pl = view.player
        cur = view.problems.get(pl.current_problem_id or "")
        if cur is None or not cur.fieldwork or pl.away_problem_id == cur.id or not pl.alive:
            return []
        if not cur.fieldwork_blocked:
            return [StartFieldwork(problem_id=cur.id)]
        others = [p for p in view.problems.values()
                  if p.attemptable and not p.closed and not p.needs_equipment and p.id != cur.id]
        best = max(others, key=lambda p: (self.problem_score(p), p.id), default=None)
        return [ChooseProblem(problem_id=best.id if best is not None and self.problem_score(best) > 0 else None)]

    def commands(self, view: PlayerView) -> list[Command]:  # type: ignore[valid-type]
        """Extra commands to issue before advancing (e.g. publishing held results)."""
        out: list[Command] = []  # type: ignore[valid-type]
        if self.hold_terms > 0:
            now = view.date.index
            for f in view.held_findings:
                if now - f.completed_term >= self.hold_terms:
                    out.append(PublishFinding(finding_id=f.id))
        if self.replicate_every and view.player.replicating_finding_id is None and view.date.index % self.replicate_every == 0:
            target = self.replication_target(view)
            if target is not None:
                out.append(StartReplication(finding_id=target))
        if self.retire_age is not None and view.can_retire and view.player.age >= self.retire_age and view.date.term == 2:
            out.append(Retire())
        out.extend(self.workshop(view))
        out.extend(self.collaborate(view))
        out.extend(self.paradigms(view))
        out.extend(self.fieldwork(view))
        out.extend(self.circle(view))
        out.extend(self.socialize(view))
        return out

    keep_in_touch = 0  # D5.2: letters (touches) a term to friends not written to lately
    visit_every = 0  # D5.2: terms between visits (an invest) to the closest friend; 0: never
    ask_students = False  # D5.2: once a year, ask each student what they want (a touch)
    host_evenings = False  # D5.2: once a year, a seminar evening for the friendliest colleague at home (an engage)
    advising_style = "balanced"  # D5.1

    def socialize(self, view: PlayerView) -> list[Command]:  # type: ignore[valid-type]
        """Keep friendships from fading with cheap letters; now and then a visit; a word with each student."""
        out: list = []
        if view.player.advising_style != self.advising_style:
            out.append(SetAdvisingStyle(style_id=self.advising_style))
        if not (self.keep_in_touch or self.visit_every or self.ask_students) or view.game_over:
            return out
        now = view.date.index
        last = self.__dict__.setdefault("_touched", {})
        if now < self.__dict__.get("_touched_at", -1):  # a new game with the same policy object
            last.clear()
        self.__dict__["_touched_at"] = now
        friends = sorted(((fr, cid) for cid, fr in view.friendships.items() if fr >= 30), reverse=True)
        due = [cid for _, cid in friends if now - last.get(cid, -99) >= 3]
        for cid in due[: self.keep_in_touch]:
            out.append(QueueInteraction(interaction_id="write_to", target_id=cid))
            last[cid] = now
        if self.visit_every and friends and now % self.visit_every == 1:  # queued in the summer, paid in the vacation
            out.append(QueueInteraction(interaction_id="visit", target_id=friends[0][1]))
        if self.host_evenings and view.date.term == 0 and view.player.university_id:  # an engage, once a year
            here = [(fr, cid) for fr, cid in friends if cid in view.colleague_ids]
            if here:
                out.append(QueueInteraction(interaction_id="host_evening", target_id=here[0][1]))
        if self.ask_students and view.date.term == 0:
            out.extend(QueueInteraction(interaction_id="ask_wants", target_id=s.id) for s in view.students[:4])
        return out

    circles: tuple[str, ...] = ()  # D2: preferred circles, in order (empty: none in particular)

    def circle(self, view: PlayerView) -> list[Command]:  # type: ignore[valid-type]
        """Keep to the first preferred circle that is open."""
        if not self.circles:
            return []
        open_ = [c.id for c in view.player.circles if c.locked is None]
        want = next((c for c in self.circles if c in open_), None)
        return [SetCircle(circle_id=want)] if want and want != view.player.circle else []

    credit_split = "contribution"  # generous | contribution | self_serving
    accept_invitations = True  # join an NPC friend's work when asked
    convert_at: float | None = 0.34  # convert once this share of chairs has (None: never)
    back_students = True  # back a student who takes up a paradigm's founding question
    accept_editorship = True  # take a journal when offered
    desk = "accept"  # accept | revise | reject | sit: what to do with notable submissions
    favor_school = False  # vote, judge and nominate for the lineage when it's on offer
    use_hands = False  # set students to work on the player's own problem
    invite_friends = False  # once a year, invite the friendliest colleague in the field onto the player's problem

    def paradigms(self, view: PlayerView) -> list[Command]:  # type: ignore[valid-type]
        """Once a year: convert when enough of the field has."""
        if self.convert_at is None or view.date.term != 0:
            return []
        return [
            DeclareStance(paradigm_id=pv.id, stance="converts")
            for pv in view.paradigms
            if pv.can_declare and pv.player_stance != "converts" and pv.chairs
            and pv.converts / pv.chairs >= self.convert_at
        ]

    def collaborate(self, view: PlayerView) -> list[Command]:  # type: ignore[valid-type]
        pid = view.player.current_problem_id
        if pid is None or view.date.term != 0:
            return []
        out: list[Command] = []  # type: ignore[valid-type]
        team = {m.id for m in view.player.team}
        if self.use_hands:
            for s in view.students:
                if s.id not in team and (s.current_problem_id is None or s.progress < 0.25):
                    out.append(AssignStudentProblem(student_id=s.id, problem_id=pid))
        if self.invite_friends and not any(m.role == "colleague" for m in view.player.team):
            friends = [
                (f, cid) for cid, f in view.friendships.items()
                if f >= 20 and cid in view.characters and view.characters[cid].alive
                and view.characters[cid].discipline_id == view.player.discipline_id
                and view.characters[cid].position.value not in ("none", "student")
            ]
            if friends:
                out.append(InviteCollaborator(character_id=max(friends)[1]))
        return out

    invest_reserve: float | None = None  # buy apparatus while money stays above this plus the price
    petition_min_chance: float | None = None  # petition for an institute when the chance is at least this

    def workshop(self, view: PlayerView) -> list[Command]:  # type: ignore[valid-type]
        """Once a year: perhaps buy a level of apparatus for the current program, perhaps petition."""
        w = view.workshop
        if w is None or view.date.term != 0:
            return []
        out: list[Command] = []  # type: ignore[valid-type]
        if self.petition_min_chance is not None and w.petition_locked_reason is None and w.petition_chance >= self.petition_min_chance:
            out.append(PetitionInstitute())
        if self.invest_reserve is not None:
            cur = view.problems.get(view.player.current_problem_id or "")
            program = cur.program_name if cur else None
            buyable = [o for o in w.offers if o.locked_reason is None and o.next_cost is not None
                       and view.player.money >= o.next_cost + self.invest_reserve]
            buyable.sort(key=lambda o: (program not in o.program_names, -o.per_level / o.next_cost, o.kind_id))
            if buyable:
                out.append(BuyEquipment(kind_id=buyable[0].kind_id))
        return out


def _replication_target(view: PlayerView) -> str | None:
    """D3: the most important finding you have a doubt about and haven't checked; else (before D3) the most important
    doubtful finding in your field that isn't yours."""
    doubted = [f for f in view.findings.values() if f.my_doubt and f.my_doubt.startswith("You have") and not f.refuted
               and f.published_term is not None and view.player.id not in f.authors]
    if doubted:
        return max(doubted, key=lambda f: (f.importance_estimate, f.id)).id
    if any(f.my_doubt for f in view.findings.values()) or Policy.doubts_only:
        return None
    best, best_score = None, 0.0
    for f in view.findings.values():
        if f.published_term is None or f.refuted or view.player.id in f.authors or f.discipline_id != view.player.discipline_id:
            continue
        score = f.importance_estimate * (1.0 - f.confidence)
        if score > best_score:
            best, best_score = f.id, score
    return best


Policy.replication_target = staticmethod(_replication_target)  # type: ignore[attr-defined]


class NullPolicy(Policy):
    name = "null"
    max_students = 0
    retire_age = None

    def choose_allocation(self, view: PlayerView) -> dict[ActionType, float] | None:
        return None


class MaxResearch(Policy):
    name = "max_research"
    allocation = {A.RESEARCH: 0.9, A.READ: 0.1}
    credit_split = "self_serving"
    use_hands = True
    accept_invitations = False
    convert_at = 0.0
    invite_friends = True
    max_students = 1
    accept_editorship = False  # stays at the bench


class SchoolBuilder(Policy):
    name = "school_builder"
    allocation = {A.RESEARCH: 0.25, A.READ: 0.05, A.ADVISE: 0.4, A.LECTURE: 0.1, A.CULTIVATE: 0.1, A.CORRESPOND: 0.1}
    research_floor = 0.3  # a strategy, not a caricature (10, Phase 0.3)
    invest_reserve = 6000.0
    petition_min_chance = 0.4
    credit_split = "generous"
    invite_friends = True
    convert_at = 0.2
    max_students = 8
    lobby_with_name = True
    favor_school = True


class Cautious(Policy):
    name = "cautious"
    allocation = {A.RESEARCH: 0.45, A.READ: 0.05, A.ADVISE: 0.2, A.LECTURE: 0.1, A.CULTIVATE: 0.05, A.CORRESPOND: 0.1, A.ADMINISTRATION: 0.05}
    invest_reserve = 10000.0
    petition_min_chance = 0.6
    hold_terms = 2
    max_students = 2
    replicate_every = 6
    convert_at = 0.5
    back_students = False
    desk = "revise"


class ProdigyHunter(Policy):
    name = "prodigy_hunter"
    allocation = {A.RESEARCH: 0.4, A.READ: 0.05, A.ADVISE: 0.3, A.FUNDRAISE: 0.15, A.CULTIVATE: 0.1}
    invest_reserve = 4000.0
    max_students = 3
    min_signal = 12.0
    convert_at = 0.0

    def commands(self, view: PlayerView) -> list[Command]:  # type: ignore[valid-type]
        """Focus advising on the student who looks most gifted."""
        out = super().commands(view)
        if view.students:
            best = max(view.students, key=lambda s: s.estimates["insight"].mean)
            for s in view.students:
                want = 3.0 if s.id == best.id else 1.0
                if s.advising_weight != want:
                    out.append(SetAdvisingWeight(student_id=s.id, weight=want))
        return out


class CareerArc(Policy):
    """The way the design expects a good player to play (10, Phase 0.3); the default for balance reads.

    Research-heavy until about 40, shifting to advising by 55. Students from about 30, up to four at a time.
    Generous with students' credit, fair with colleagues'.
    """

    name = "career_arc"
    young = {A.RESEARCH: 0.55, A.READ: 0.10, A.ADVISE: 0.15}
    old = {A.RESEARCH: 0.25, A.READ: 0.10, A.ADVISE: 0.40}
    scutwork = {A.LECTURE: 0.3, A.FUNDRAISE: 0.2, A.CULTIVATE: 0.2, A.CORRESPOND: 0.2, A.ADMINISTRATION: 0.1}
    shift_from, shift_to = 40, 55
    students_from = 30
    max_students = 4
    invest_reserve = 6000.0
    petition_min_chance = 0.5
    use_hands = True
    invite_friends = True
    lobby_with_name = True
    circles = ("salon", "naturforscher", "philologenversammlung", "academy")
    replicate_every = 9  # D3: look into a doubt every three years or so
    on_reading = "support_strong"  # support when strong, sit when weak, never attack
    on_attacked = "patch"
    on_letter = "patch"
    on_cadet = "reconcile"
    keep_in_touch = 2
    visit_every = 6
    ask_students = True
    host_evenings = True

    def target_allocation(self, view: PlayerView) -> dict[ActionType, float]:
        t = (view.player.age - self.shift_from) / (self.shift_to - self.shift_from)
        core = {a: _lerp(self.young.get(a, 0.0), self.old.get(a, 0.0), t) for a in (A.RESEARCH, A.READ, A.ADVISE)}
        rest = 1.0 - sum(core.values())
        alloc = {**core, **{a: rest * w for a, w in self.scutwork.items()}}
        # Avoid sustained level 3 (10, M9): ease off whatever the budget says is costing stress.
        b = getattr(view.player, "budget", None)
        if getattr(view.player, "stress_level", 0) >= 3 and b is not None:
            for a in list(alloc):
                if b.stress_by_action.get(a.value, 0.0) > 0:
                    alloc[a] *= 0.3
            total = sum(alloc.values()) or 1.0
            alloc = {a: v / total for a, v in alloc.items()}
        return alloc

    def student_cap(self, view: PlayerView) -> int:
        return self.max_students if view.player.age >= self.students_from else 0

    def decide(self, view: PlayerView, decision: Decision) -> str:
        choice = super().decide(view, decision)
        # Already strained (level 2+): take the option without a stress price, if the price is what's in the way.
        if getattr(view.player, "stress_level", 0) >= 2:
            chosen = next((o for o in decision.options if o.id == choice), None)
            def priced(label: str) -> bool:
                return re.search(r"\+\d+ stress", label) is not None

            if chosen is not None and priced(chosen.label):
                calm = [o for o in decision.options if o.enabled and not priced(o.label)]
                if calm and decision.kind in (PUBLISH_OR_HOLD, CREDIT_SPLIT):
                    return calm[0].id
        return choice

    def split_credit(self, view: PlayerView, decision: Decision) -> str:
        f = view.findings.get(decision.payload.get("finding_id", ""))
        mine = {s.id for s in view.students}
        others = [a for a in (f.authors if f else {}) if a != view.player.id]
        return "generous" if others and all(a in mine for a in others) else "contribution"


class Polemicist(CareerArc):
    """D3: the career arc, but checks every doubt it has and attacks on weak readings (inconclusive or leaning
    against). The spec expects it to lose on average."""

    name = "polemicist"
    replicate_every = 3
    on_reading = "attack"
    on_attacked = "reply"
    on_letter = "dig_in"


class Critic(CareerArc):
    """D3: checks its doubts as often as the polemicist, but attacks only on a strong reading against."""

    name = "critic"
    replicate_every = 3
    on_reading = "critic"


POLICIES: dict[str, type[Policy]] = {
    p.name: p for p in (NullPolicy, MaxResearch, SchoolBuilder, Cautious, ProdigyHunter, CareerArc, Polemicist, Critic)
}
