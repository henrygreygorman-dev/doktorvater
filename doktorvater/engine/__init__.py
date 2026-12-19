"""The Doktorvater simulation engine: a pure library with no UI imports.

Public API:

    content = load_content()
    state = new_game(content, seed=1)
    view = player_view(state, content)          # the only thing a UI/policy reads
    apply_command(state, content, SetAllocation(allocation={...}))
    apply_command(state, content, ResolveDecision(decision_id=..., option_id=...))
    advance_term(state, content)                # one whole term
    save_game(state, path); load_game(path, content)
"""

from .commands import (
    AssignStudentProblem,
    ChooseProblem,
    Command,
    CommandError,
    PublishFinding,
    ResolveDecision,
    Retire,
    StartFieldwork,
    ComeHome,
    SetPromptCap,
    SetCircle,
    SetAdvisingStyle,
    RushPublication,
    SetAdvisingWeight,
    SetAllocation,
    StartReplication,
    StopReplication,
    BuyEquipment,
    PetitionInstitute,
    DeclareStance,
    ResignEditorship,
    InviteCollaborator,
    EndCollaboration,
    apply_command,
)
from .content import Content, load_content
from .glossary import background_text, glossary, trait_text
from .model import GameState
from .save import load_game, save_game, to_json
from .session import AdvanceResult, Session
from .setup import new_game
from .turn import TurnError, advance_term
from .view import PlayerView, player_view

__all__ = [
    "background_text",
    "glossary",
    "trait_text",
    "AdvanceResult",
    "AssignStudentProblem",
    "ChooseProblem",
    "Command",
    "CommandError",
    "Content",
    "GameState",
    "PlayerView",
    "PublishFinding",
    "ResolveDecision",
    "Retire",
    "StartFieldwork",
    "ComeHome",
    "SetPromptCap",
    "SetCircle",
    "SetAdvisingStyle",
    "RushPublication",
    "Session",
    "SetAdvisingWeight",
    "SetAllocation",
    "StartReplication",
    "StopReplication",
    "BuyEquipment",
    "PetitionInstitute",
    "DeclareStance",
    "ResignEditorship",
    "InviteCollaborator",
    "EndCollaboration",
    "TurnError",
    "advance_term",
    "apply_command",
    "load_content",
    "load_game",
    "new_game",
    "player_view",
    "save_game",
    "to_json",
]
