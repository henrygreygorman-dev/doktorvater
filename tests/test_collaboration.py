"""M6: joint work, students as hands, and credit (04 "Collaboration")."""

import pytest

from doktorvater.engine import (
    AssignStudentProblem, ChooseProblem, CommandError, EndCollaboration, InviteCollaborator, ResolveDecision,
    apply_command, new_game, player_view,
)
from doktorvater.engine.characters import generate_character
from doktorvater.engine.decisions import open_decision
from doktorvater.engine.model import DecisionOption, Position
from doktorvater.engine.systems import collaboration as CO
from doktorvater.engine.systems import research, testing
from doktorvater.engine.systems.awareness import learn

from .helpers import clear_npc_traits


def _setup(content, seed=1, discipline="chemistry"):
    state = new_game(content, seed)
    p = state.player
    p.discipline_id, p.university_id, p.position = discipline, "berlin", Position.ORDINARIUS
    pr = next(x for x in state.problems.values() if x.minor and x.discipline_id == discipline and not x.closed)
    research.set_current_problem(state, p, pr.id)
    return state, p, pr


def _person(state, content, position, discipline="chemistry", uni="berlin", advisor=None):
    c = generate_character(state, content, university=content.universities[uni], discipline_id=discipline,
                           position=position, birth_year=state.date.year - (22 if position == Position.STUDENT else 40))
    clear_npc_traits(c)
    c.traits = [t for t in c.traits if t not in ("vain", "ambitious", "solitary")]
    c.hidden_traits = [t for t in c.hidden_traits if t not in ("vain", "ambitious", "solitary")]
    if advisor is not None:
        c.advisor_ids = [advisor.id]
    state.characters[c.id] = c
    return c


def test_a_student_on_your_problem_works_as_your_hands(content):
    state, p, pr = _setup(content)
    s = _person(state, content, Position.STUDENT, advisor=p)
    apply_command(state, content, AssignStudentProblem(student_id=s.id, problem_id=pr.id))
    assert s.joined_id == p.id and s.id in p.team_ids
    research.run_research(state, content, {s.id: 3.0})
    assert pr.progress_true.get(s.id, 0.0) == 0.0  # no private race with your own student
    assert pr.progress_true[p.id] > 0
    assert pr.team_work[p.id][s.id] == pytest.approx(pr.progress_true[p.id])
    team = player_view(state, content).player.team
    assert [(m.id, m.role) for m in team] == [(s.id, "hands")]


def test_hands_count_for_more_in_experimental_fields(content):
    state, p, pr = _setup(content, discipline="chemistry")
    s = _person(state, content, Position.STUDENT, advisor=p)
    s.stats_true.rigor = 10.0
    CO.join(state, s, p)
    chem = CO.efficiency(state, content, s, p, pr)
    state2, p2, pr2 = _setup(content, discipline="philology")
    s2 = _person(state2, content, Position.STUDENT, discipline="philology", advisor=p2)
    s2.stats_true.rigor = 10.0
    CO.join(state2, s2, p2)
    assert chem > CO.efficiency(state2, content, s2, p2, pr2)
    s.stats_true.rigor = 18.0
    assert CO.efficiency(state, content, s, p, pr) > chem
    s.university_id = "leipzig"  # by correspondence
    assert CO.efficiency(state, content, s, p, pr) < chem


def test_a_team_works_with_its_best_insight_and_partners_cover_the_field(content):
    state, p, pr = _setup(content)
    p.stats_true.insight = 5.0
    solo = research.expected_progress_per_month(state, content, p, pr)
    col = _person(state, content, Position.ORDINARIUS)
    col.stats_true.insight = 18.0
    CO.join(state, col, p)
    assert research.expected_progress_per_month(state, content, p, pr) > solo
    # a physicist on a chemistry problem is off-field alone, not with a chemist beside them
    state.player.discipline_id = "physics"
    CO.disband(state, p)
    alone = research.expected_progress_per_month(state, content, p, pr)
    col.stats_true.insight = p.stats_true.insight
    CO.join(state, col, p)
    assert research.expected_progress_per_month(state, content, p, pr) > alone


def test_joint_findings_list_every_contributor_with_true_shares(content):
    state, p, pr = _setup(content)
    col = _person(state, content, Position.ORDINARIUS)
    CO.join(state, col, p)
    pr.team_work[p.id] = {p.id: 3.0, col.id: 1.0}
    f = research.create_finding(state, content, p, pr)
    assert [a.character_id for a in f.authors] == [p.id, col.id]
    assert [a.work_share for a in f.authors] == [0.75, 0.25]
    assert col.joined_id is None and not p.team_ids and p.id not in pr.team_work


def test_credit_splits_and_their_consequences(content):
    state, p, pr = _setup(content)
    s = _person(state, content, Position.STUDENT, advisor=p)
    s.affinity_to_advisor = 50.0
    work = {p.id: 0.6, s.id: 0.4}
    gen = CO.split_shares(work, p.id, "generous", content)
    selfish = CO.split_shares(work, p.id, "self_serving", content)
    assert gen[p.id] < 0.6 < selfish[p.id]
    assert sum(gen.values()) == pytest.approx(1.0) and sum(selfish.values()) == pytest.approx(1.0)

    CO.join(state, s, p)
    pr.team_work[p.id] = {p.id: 6.0, s.id: 4.0}
    f = research.create_finding(state, content, p, pr)
    CO.apply_split(state, content, f, "self_serving")
    assert f.authors[0].credit_share == pytest.approx(selfish[p.id], abs=1e-3)
    assert s.affinity_to_advisor < 50.0
    # posterity uses the work, not the byline
    assert testing.true_share(f.authors[1]) == pytest.approx(0.4)


def test_a_vain_collaborator_holds_a_grudge(content):
    state, p, pr = _setup(content)
    a, b = _person(state, content, Position.ORDINARIUS), _person(state, content, Position.ORDINARIUS)
    b.traits.append("vain")
    for x in (a, b):
        CO.join(state, x, p)
    pr.team_work[p.id] = {p.id: 1.0, a.id: 1.0, b.id: 1.0}
    f = research.create_finding(state, content, p, pr)
    CO.apply_split(state, content, f, "self_serving")
    assert state.relationship(p.id, b.id).friendship < state.relationship(p.id, a.id).friendship


def test_the_player_chooses_the_split_and_publishing_first_means_by_contribution(content):
    state, p, pr = _setup(content)
    col = _person(state, content, Position.ORDINARIUS)
    CO.join(state, col, p)
    pr.team_work[p.id] = {p.id: 1.0, col.id: 1.0}
    f = research.create_finding(state, content, p, pr)
    CO.open_credit_split(state, content, f)
    assert any(d.kind == CO.CREDIT_SPLIT for d in state.pending_decisions)
    research.publish(state, content, f)
    assert f.credit_split == "contribution"
    assert not any(d.kind == CO.CREDIT_SPLIT for d in state.pending_decisions)


def test_inviting_a_colleague(content):
    state, p, pr = _setup(content, seed=2)
    col = _person(state, content, Position.EXTRAORDINARIUS)
    with pytest.raises(CommandError, match="close enough"):
        apply_command(state, content, InviteCollaborator(character_id=col.id))
    state.relationship(p.id, col.id).friendship = 100.0
    joined = False
    for _ in range(20):  # the chance is high but not certain; a refusal blocks only for the year
        try:
            apply_command(state, content, InviteCollaborator(character_id=col.id))
        except CommandError:
            state.event_flags = [f for f in state.event_flags if not f.startswith("invite_declined")]
            continue
        if col.joined_id == p.id:
            joined = True
            break
        state.event_flags = [f for f in state.event_flags if not f.startswith("invite_declined")]
    assert joined and col.current_problem_id == pr.id
    apply_command(state, content, EndCollaboration(character_id=col.id))
    assert col.joined_id is None and col.id not in p.team_ids


def test_changing_course_releases_the_team(content):
    state, p, pr = _setup(content)
    s = _person(state, content, Position.STUDENT, advisor=p)
    CO.join(state, s, p)
    other = next(x for x in state.problems.values()
                 if x.minor and x.discipline_id == "chemistry" and not x.closed and x.id != pr.id)
    learn(state, p, other, "test")
    apply_command(state, content, ChooseProblem(problem_id=other.id))
    assert s.joined_id is None and not p.team_ids


def test_a_lead_who_did_none_of_the_work_is_still_an_author(content):
    state, p, pr = _setup(content)
    s = _person(state, content, Position.STUDENT, advisor=p)
    CO.join(state, s, p)
    pr.team_work[p.id] = {p.id: 0.0, s.id: 5.0}
    f = research.create_finding(state, content, p, pr)
    assert [a.character_id for a in f.authors] == [p.id, s.id]
    assert [a.work_share for a in f.authors] == [0.0, 1.0]
    CO.apply_split(state, content, f, "generous")
    assert sum(a.credit_share for a in f.authors) == pytest.approx(1.0)


def _inviting_friend(state, content, p):
    lead = _person(state, content, Position.ORDINARIUS)
    lead.traits = [t for t in lead.traits if t != "generous"] + ["possessive"]
    lead.hidden_traits = [t for t in lead.hidden_traits if t != "generous"]
    q = next(x for x in state.problems.values()
             if x.minor and x.discipline_id == p.discipline_id and not x.closed and x.id != p.current_problem_id)
    lead.current_problem_id = q.id
    state.relationship(p.id, lead.id).friendship = 60.0
    return lead, q


def test_an_npc_friend_may_invite_the_player(content):
    state, p, pr = _setup(content)
    state.relationships = {}  # only our friend can ask
    lead, q = _inviting_friend(state, content, p)
    for _ in range(50):
        CO.maybe_invite_player(state, content)
        if any(d.kind == CO.COLLAB_INVITE for d in state.pending_decisions):
            break
    d = next(d for d in state.pending_decisions if d.kind == CO.COLLAB_INVITE)
    assert d.payload["lead_id"] == lead.id and "Possessive" in d.prompt
    apply_command(state, content, ResolveDecision(decision_id=d.id, option_id="accept"))
    assert p.joined_id == lead.id and p.current_problem_id == q.id and p.id in lead.team_ids
    # the player's months go into the lead's progress, and the view shows the team's progress
    research.run_research(state, content, {p.id: 2.0})
    assert q.progress_true.get(p.id, 0.0) == 0.0 and q.progress_true[lead.id] > 0
    v = player_view(state, content)
    assert v.player.joined_lead == lead.name and v.problems[q.id].player_progress > 0
    with pytest.raises(ValueError, match="lead decides"):
        research.rush(state, content, p)


def test_the_player_learns_the_split_an_npc_lead_chose(content):
    state, p, pr = _setup(content)
    lead, q = _inviting_friend(state, content, p)
    CO.join(state, p, lead)
    q.team_work[lead.id] = {lead.id: 1.0, p.id: 3.0}
    f = research.create_finding(state, content, lead, q)
    CO.apply_split(state, content, f, CO.npc_split(lead))
    assert f.credit_split == "self_serving"
    mine = next(a for a in f.authors if a.character_id == p.id)
    assert mine.credit_share < mine.work_share == 0.75
    assert any("in their own favour" in d.prompt for d in state.pending_decisions)
    assert testing.true_share(mine) == 0.75  # posterity knows


def test_declining_costs_a_little_friendship(content):
    state, p, pr = _setup(content)
    lead, q = _inviting_friend(state, content, p)
    d = open_decision(state, CO.COLLAB_INVITE, "test",
                      [DecisionOption(id="accept", label="a"), DecisionOption(id="decline", label="d")],
                      character_id=p.id, payload={"lead_id": lead.id, "problem_id": q.id})
    apply_command(state, content, ResolveDecision(decision_id=d.id, option_id="decline"))
    assert state.relationship(p.id, lead.id).friendship == 60.0 - content.balance.collaboration.decline_friendship
    assert p.joined_id is None
