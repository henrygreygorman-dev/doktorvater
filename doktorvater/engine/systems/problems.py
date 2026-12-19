"""The shared discovery tree: problem instantiation, availability and generation."""

from __future__ import annotations

from ..content import Content, ProgramDef
from ..model import GameState, Problem, ProgramState

MINOR_NAME_FORMS = (
    "On {t}",
    "A note on {t}",
    "Investigations concerning {t}",
    "New observations on {t}",
    "Remarks on {t}",
    "Contributions to the study of {t}",
)


def instantiate_programs(state: GameState, content: Content) -> None:
    """Create the hand-authored problems for every program."""
    scale = content.balance.research.difficulty_scale
    noise = content.balance.problems.estimate_noise_sd
    for prog_id in sorted(content.programs):
        prog = content.programs[prog_id]
        state.programs[prog.id] = ProgramState(id=prog.id)
        for p in prog.problems:
            state.problems[p.id] = Problem(
                id=p.id,
                program_id=prog.id,
                discipline_id=prog.discipline_of(p),
                name=p.name,
                type=p.type,  # type: ignore[arg-type]
                difficulty=p.difficulty * scale,
                importance_true=p.importance,
                importance_estimate=round(p.importance * state.rng.lognormal_noise(noise), 2),
                requires=list(p.requires),
                earliest_year=p.earliest_year,
                is_anomaly=p.is_anomaly,
                min_equipment=dict(p.min_equipment),
                fieldwork=p.fieldwork.model_dump() if p.fieldwork is not None else None,
            )
    from .paradigms import seed

    seed(state, content)


def requirements_met(state: GameState, problem: Problem) -> bool:
    return all(state.problems[r].finding_id is not None for r in problem.requires)


def is_open(state: GameState, problem: Problem) -> bool:
    """Open problems are known to the world and can be attempted."""
    if problem.closed:
        return False
    if problem.discipline_id in state.pending_disciplines:  # a discipline that doesn't exist yet (10, M11.1)
        return False
    if problem.earliest_year is not None and state.date.year < problem.earliest_year:
        return False
    return requirements_met(state, problem)


def holds_finding_on(state: GameState, character_id: str, problem_id: str) -> bool:
    return any(
        (f.held or f.in_press) and f.problem_id == problem_id and any(a.character_id == character_id for a in f.authors)
        for f in state.findings.values()
    )


def open_problems(state: GameState, discipline_id: str | None = None) -> list[Problem]:
    return [
        state.problems[k]
        for k in sorted(state.problems)
        if is_open(state, state.problems[k])
        and (discipline_id is None or state.problems[k].discipline_id == discipline_id)
    ]


def held_problems_by_character(state: GameState) -> dict[str, set[str]]:
    """Character id -> problems on which they hold an unpublished finding."""
    out: dict[str, set[str]] = {}
    for f in state.findings.values():
        if f.held or f.in_press:
            for a in f.authors:
                out.setdefault(a.character_id, set()).add(f.problem_id)
    return out


def attemptable_by(state: GameState, character_id: str) -> list[Problem]:
    """Open problems this character knows of, has the apparatus for, and isn't already holding a result on."""
    from .awareness import knows
    from .equipment import lacking

    c = state.characters[character_id]
    held = {
        f.problem_id
        for f in state.findings.values()
        if (f.held or f.in_press) and any(a.character_id == character_id for a in f.authors)
    }
    return [p for p in open_problems(state) if p.id not in held and knows(c, p) and not lacking(state, c, p)]


def generate_minor_problem(state: GameState, content: Content, prog: ProgramDef, discipline_id: str) -> Problem:
    rng = state.rng
    pb = content.balance.problems
    disc = content.disciplines[discipline_id]
    topic = rng.choice(prog.minor_topics)
    name = rng.choice(MINOR_NAME_FORMS).format(t=topic)

    # Build on recent published work in the program, so dependency trees grow.
    solved = sorted(
        (p for p in state.problems.values() if p.program_id == prog.id and p.finding_id is not None),
        key=lambda p: (state.findings[p.finding_id].published_term or 0, p.id),  # type: ignore[index]
    )[-6:]
    k = min(len(solved), rng.randint(0, pb.minor_max_requires))
    requires = sorted(p.id for p in rng.sample(solved, k)) if k else []

    roll = rng.random()
    ptype = "result" if roll < 0.7 else "method" if roll < 0.85 else ("instrument" if disc.experimental else "corpus")
    importance = pb.minor_importance_median * rng.lognormal_noise(pb.minor_importance_sd)

    state.programs[prog.id].minor_problems_generated += 1
    problem = Problem(
        id=state.new_id("p"),
        program_id=prog.id,
        discipline_id=discipline_id,
        name=name,
        type=ptype,  # type: ignore[arg-type]
        difficulty=round(rng.uniform(pb.minor_difficulty_min, pb.minor_difficulty_max) * content.balance.research.difficulty_scale, 2),
        importance_true=round(importance, 3),
        importance_estimate=round(importance * rng.lognormal_noise(pb.estimate_noise_sd), 2),
        requires=requires,
        minor=True,
    )
    state.problems[problem.id] = problem
    return problem


def program_active(state: GameState, content: Content, program_id: str) -> bool:
    from .paradigms import program_active as active

    return active(state, content, program_id)


def ensure_minimum_problems(state: GameState, content: Content) -> None:
    """Procedurally top up each discipline so there is always work.

    Only minor problems count: they're the ones everyone in the field knows (04 "Finding problems").
    """
    from .disciplines import active

    minimum = content.balance.problems.open_min_per_discipline
    for disc_id in active(state, content):
        year = state.date.year
        programs = [content.programs[k] for k in sorted(content.programs)
                    if disc_id in content.programs[k].discipline_ids and program_active(state, content, k)
                    and (content.programs[k].minor_from is None or year >= content.programs[k].minor_from)]
        if not programs:
            continue
        missing = minimum - sum(1 for p in open_problems(state, disc_id) if p.minor)
        for _ in range(max(0, missing)):
            generate_minor_problem(state, content, state.rng.choice(programs), disc_id)
