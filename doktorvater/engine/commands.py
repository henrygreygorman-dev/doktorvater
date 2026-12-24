"""Player commands: the only way a UI or policy changes the game between terms."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from .content import Content
from .decisions import resolver_for
from .model import ActionType, GameState, Position
from .systems import awareness, collaboration, equipment, fieldwork, interactions, offices, paradigms, research, succession, testing
from .systems.lineage import current_students


class CommandError(ValueError):
    """A command was invalid in the current state. The state is unchanged."""


class _Cmd(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class SetAllocation(_Cmd):
    type: Literal["set_allocation"] = "set_allocation"
    allocation: dict[ActionType, float]


class ResolveDecision(_Cmd):
    type: Literal["resolve_decision"] = "resolve_decision"
    decision_id: str
    option_id: str


class SetPromptCap(_Cmd):
    """How many choices a term should reach you (2 to 5): "ask me less / more" (12, D1.5)."""

    type: Literal["set_prompt_cap"] = "set_prompt_cap"
    cap: int


class SetCircle(_Cmd):
    """Where your cultivation months go (12, D2.2): a circle id from circles.yaml, or None for none in particular."""

    type: Literal["set_circle"] = "set_circle"
    circle_id: str | None


class SetAdvisingStyle(_Cmd):
    """How you advise all your students (12, D5.1): a style id from advising.yaml."""

    type: Literal["set_advising_style"] = "set_advising_style"
    style_id: str


class ChooseProblem(_Cmd):
    """Switch the player character's problem (progress on the old one is kept). None = read widely."""

    type: Literal["choose_problem"] = "choose_problem"
    problem_id: str | None


class PublishFinding(_Cmd):
    """Publish a result the player is holding."""

    type: Literal["publish_finding"] = "publish_finding"
    finding_id: str


class RushPublication(_Cmd):
    """Publish the current problem early, at a Rigor penalty on soundness."""

    type: Literal["rush_publication"] = "rush_publication"


class AssignStudentProblem(_Cmd):
    """Set one of your doctoral students to work on a problem (their progress on the old one is kept)."""

    type: Literal["assign_student_problem"] = "assign_student_problem"
    student_id: str
    problem_id: str


class SetAdvisingWeight(_Cmd):
    """How much of your advising time this student gets, relative to the others (default 1)."""

    type: Literal["set_advising_weight"] = "set_advising_weight"
    student_id: str
    weight: float


class StartReplication(_Cmd):
    """Spend research months (2-4) repeating someone else's published finding."""

    type: Literal["start_replication"] = "start_replication"
    finding_id: str


class StopReplication(_Cmd):
    """Abandon a replication in progress (the months spent are lost)."""

    type: Literal["stop_replication"] = "stop_replication"


class BuyEquipment(_Cmd):
    """Buy the next level of an apparatus for your university, out of your own pocket."""

    type: Literal["buy_equipment"] = "buy_equipment"
    kind_id: str


class PetitionInstitute(_Cmd):
    """Petition the ministry for an institute in your field at your university (costs prestige)."""

    type: Literal["petition_institute"] = "petition_institute"


class DeclareStance(_Cmd):
    """Take a side on a challenged paradigm (04 "Paradigm shifts"): converts | waits | resists."""

    type: Literal["declare_stance"] = "declare_stance"
    paradigm_id: str
    stance: Literal["converts", "waits", "resists"]


class InviteCollaborator(_Cmd):
    """Invite a colleague (friendship 20 or more) to join your work on your current problem."""

    type: Literal["invite_collaborator"] = "invite_collaborator"
    character_id: str


class EndCollaboration(_Cmd):
    """Release someone working on your problem. What they did so far still counts at publication."""

    type: Literal["end_collaboration"] = "end_collaboration"
    character_id: str


class ResignEditorship(_Cmd):
    """Give up a journal you edit (03 "Edit a journal"). The next best-placed colleague takes it."""

    type: Literal["resign_editorship"] = "resign_editorship"
    journal_id: str


class QueueInteraction(_Cmd):
    """Plan an interaction with a person (10, M9.2): paid next term from its pool's months.

    ``params`` as the interaction needs: finding_id (share_result), vacancy_id (ask_recommendation,
    lobby_against), candidate_id (ask_recommendation)."""

    type: Literal["queue_interaction"] = "queue_interaction"
    interaction_id: str
    target_id: str
    params: dict[str, str] = Field(default_factory=dict)


class CancelInteraction(_Cmd):
    """Drop a planned interaction."""

    type: Literal["cancel_interaction"] = "cancel_interaction"
    queue_id: str


class StartFieldwork(_Cmd):
    """Set out to work on a problem that needs fieldwork, taking some of your students along (10, M11.3)."""

    type: Literal["start_fieldwork"] = "start_fieldwork"
    problem_id: str
    student_ids: list[str] = []


class ComeHome(_Cmd):
    """End a stay in the field early (10, M11.3)."""

    type: Literal["come_home"] = "come_home"


class Retire(_Cmd):
    """Retire as emeritus and hand the game to an heir (opens the succession choice)."""

    type: Literal["retire"] = "retire"


Command = Annotated[
    SetAllocation | ResolveDecision | ChooseProblem | PublishFinding | RushPublication
    | AssignStudentProblem | SetAdvisingWeight | Retire | StartReplication | StopReplication
    | BuyEquipment | PetitionInstitute | InviteCollaborator | EndCollaboration | DeclareStance | ResignEditorship
    | QueueInteraction | CancelInteraction | StartFieldwork | ComeHome | SetPromptCap | SetCircle | SetAdvisingStyle,
    Field(discriminator="type"),
]


def normalize_allocation(allocation: dict[ActionType, float]) -> dict[ActionType, float]:
    if any(v < 0 for v in allocation.values()):
        raise CommandError("allocation fractions must be non-negative")
    total = sum(allocation.values())
    if total <= 0:
        raise CommandError("allocation must put time somewhere")
    return {a: allocation.get(a, 0.0) / total for a in ActionType}


def apply_command(state: GameState, content: Content, cmd: Command) -> None:  # type: ignore[valid-type]
    """Apply one of the player's commands. What it taught them, they are told at once, while they can act on it."""
    _apply(state, content, cmd)
    if state.game_over is None:
        awareness.flush_notice(state, content)


def _apply(state: GameState, content: Content, cmd: Command) -> None:  # type: ignore[valid-type]
    if state.game_over is not None:
        raise CommandError("the game is over")
    player = state.player

    if (isinstance(cmd, (PublishFinding, RushPublication, ChooseProblem, StartFieldwork, ComeHome, InviteCollaborator))
            and research.error_pending(state)):
        raise CommandError("decide first what to do about the error in your work")

    if isinstance(cmd, SetAllocation):
        player.allocation = normalize_allocation(cmd.allocation)
        return

    if isinstance(cmd, ResolveDecision):
        decision = next((d for d in state.pending_decisions if d.id == cmd.decision_id), None)
        if decision is None:
            raise CommandError(f"no pending decision {cmd.decision_id}")
        option = next((o for o in decision.options if o.id == cmd.option_id), None)
        if option is None:
            raise CommandError(f"decision {decision.id} has no option {cmd.option_id}")
        if not option.enabled:
            raise CommandError(f"option {option.id} is locked: {option.locked_reason}")
        state.pending_decisions.remove(decision)
        resolver_for(decision.kind)(state, content, decision, option.id)
        return

    if isinstance(cmd, SetCircle):
        from .systems import culture

        try:
            culture.set_circle(state, content, state.player, cmd.circle_id)
        except ValueError as e:
            raise CommandError(str(e)) from None
        return

    if isinstance(cmd, SetAdvisingStyle):
        from .systems import dyads

        try:
            dyads.set_style(state, content, cmd.style_id)
        except ValueError as e:
            raise CommandError(str(e)) from None
        return

    if isinstance(cmd, SetPromptCap):
        if not 2 <= cmd.cap <= 5:
            raise CommandError("ask for between 2 and 5 choices a term")
        state.prompt_cap = cmd.cap
        return

    if isinstance(cmd, StartFieldwork):
        p = state.problems.get(cmd.problem_id)
        if p is None:
            raise CommandError("no such problem")
        why = fieldwork.why_not(state, content, player, p)
        if why is not None:
            raise CommandError(f"you can't set out for that: {why}")
        allowed = {s.id: s for s in fieldwork.party_candidates(state, player)}
        if any(sid not in allowed for sid in cmd.student_ids):
            raise CommandError("only your own doctoral students at home can come along")
        fieldwork.start(state, content, player, p, [allowed[sid] for sid in cmd.student_ids])
        return

    if isinstance(cmd, ComeHome):
        if not fieldwork.in_field(player, state.date.index) or player.fieldwork_leader_id != player.id:
            raise CommandError("you aren't leading a party in the field")
        if fieldwork.unanswered(state, content):
            raise CommandError("answer the choices in front of you first")
        fieldwork.come_home(state, content, player)
        return

    if isinstance(cmd, ChooseProblem):
        if fieldwork.in_field(player, state.date.index):
            raise CommandError("you are away in the field; the problem you went for is your work until you return")
        try:
            research.set_current_problem(state, player, cmd.problem_id)
        except ValueError as e:
            raise CommandError(str(e)) from None
        return

    if isinstance(cmd, PublishFinding):
        f = state.findings.get(cmd.finding_id)
        if f is None or not f.held or not any(a.character_id == player.id for a in f.authors):
            raise CommandError("you are not holding that finding")
        research.publish(state, content, f)
        # Any open publish-or-hold prompt for it is now moot.
        state.pending_decisions = [
            d for d in state.pending_decisions if d.payload.get("finding_id") != f.id
        ]
        return

    if isinstance(cmd, RushPublication):
        try:
            research.rush(state, content, player)
        except ValueError as e:
            raise CommandError(str(e)) from None
        return

    if isinstance(cmd, (AssignStudentProblem, SetAdvisingWeight)):
        student = state.characters.get(cmd.student_id)
        if student is None or student not in current_students(state, player.id):
            raise CommandError("that is not one of your current students")
        if isinstance(cmd, SetAdvisingWeight):
            if cmd.weight < 0:
                raise CommandError("advising weight must be non-negative")
            player.advising_weights[student.id] = float(cmd.weight)
            return
        p = state.problems.get(cmd.problem_id)
        if p is None or not awareness.knows(player, p):
            raise CommandError("you don't know of that problem")
        awareness.learn(state, student, p)  # assigning a problem is teaching it
        try:
            research.set_current_problem(state, student, cmd.problem_id)
        except ValueError as e:
            raise CommandError(str(e)) from None
        lead = state.characters.get(player.joined_id or "") or player
        if cmd.problem_id == player.current_problem_id and lead.current_problem_id == cmd.problem_id:
            collaboration.join(state, student, lead)  # your problem: they work as your hands (or join your lead's team)
        return

    if isinstance(cmd, InviteCollaborator):
        c = state.characters.get(cmd.character_id)
        if c is None:
            raise CommandError("no such person")
        try:
            collaboration.invite(state, content, player, c)
        except ValueError as e:
            raise CommandError(str(e)) from None
        return

    if isinstance(cmd, EndCollaboration):
        c = state.characters.get(cmd.character_id)
        if c is None or c.id not in player.team_ids:
            raise CommandError("they aren't working with you")
        collaboration.leave(state, c)
        c.current_problem_id = None
        state.add_log(f"{c.name} stops working on {player.name}'s problem.", kind="collaboration",
                      character_ids=[player.id, c.id])
        return

    if isinstance(cmd, StartReplication):
        f = state.findings.get(cmd.finding_id)
        if f is None or not f.published:
            raise CommandError("no such published finding")
        try:
            testing.start_replication(state, content, player, f)
        except ValueError as e:
            raise CommandError(str(e)) from None
        return

    if isinstance(cmd, StopReplication):
        if player.replicating_finding_id is None:
            raise CommandError("you aren't replicating anything")
        testing.stop_replication(player)
        return

    if isinstance(cmd, BuyEquipment):
        try:
            equipment.player_buy(state, content, player, cmd.kind_id)
        except ValueError as e:
            raise CommandError(str(e)) from None
        return

    if isinstance(cmd, PetitionInstitute):
        try:
            equipment.petition(state, content, player)
        except ValueError as e:
            raise CommandError(str(e)) from None
        return

    if isinstance(cmd, DeclareStance):
        try:
            paradigms.declare(state, content, cmd.paradigm_id, cmd.stance)
        except ValueError as e:
            raise CommandError(str(e)) from None
        return

    if isinstance(cmd, ResignEditorship):
        try:
            offices.resign(state, content, cmd.journal_id)
        except ValueError as e:
            raise CommandError(str(e)) from None
        return

    if isinstance(cmd, QueueInteraction):
        try:
            interactions.queue(state, content, cmd.interaction_id, cmd.target_id, cmd.params)
        except ValueError as e:
            raise CommandError(str(e)) from None
        return

    if isinstance(cmd, CancelInteraction):
        try:
            interactions.cancel(state, cmd.queue_id)
        except ValueError as e:
            raise CommandError(str(e)) from None
        return

    if isinstance(cmd, Retire):
        sb = content.balance.succession
        if player.position in (Position.EMERITUS, Position.STUDENT):
            raise CommandError("only a working scholar can retire")
        if player.age(state.date.year) < sb.retire_min_age:
            raise CommandError(f"too young to retire (minimum age {sb.retire_min_age})")
        if any(d.kind == succession.SUCCESSION for d in state.pending_decisions):
            raise CommandError("a succession is already being decided")
        if state.pending_decisions:
            raise CommandError("answer the choices in front of you first")
        if not succession.open_succession(state, content, retiring=True):
            raise CommandError("no one in the lineage is willing and able to carry on")
        return

    raise CommandError(f"unknown command {cmd!r}")
