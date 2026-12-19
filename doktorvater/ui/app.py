"""Minimal terminal UI (Textual). A thin layer over ``engine.Session``.

The UI never touches the GameState: it reads ``session.view()`` and acts
through commands, so hidden information cannot leak into the display.
"""

from __future__ import annotations

import asyncio
import time
from pathlib import Path

from rich.text import Text
from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, DataTable, Footer, Header, Input, Label, RichLog, Static, TabbedContent, TabPane

from doktorvater.engine import (
    AssignStudentProblem,
    ChooseProblem,
    ComeHome,
    CommandError,
    DeclareStance,
    PublishFinding,
    ResolveDecision,
    RushPublication,
    Retire,
    Session,
    SetAdvisingWeight,
    SetAllocation,
    StartReplication,
    StopReplication,
    BuyEquipment,
    PetitionInstitute,
    InviteCollaborator,
    EndCollaboration,
    ResignEditorship,
    StartFieldwork,
)
from doktorvater.engine.model import ActionType, Decision, DecisionOption
from doktorvater.engine.view import LOOKED_AWAY, SEEN, SHATTERING, PlayerView

from . import render

DEFAULT_SAVE = Path("saves") / "quicksave.json"


class ChoiceScreen(ModalScreen[str | None]):
    """A prompt and a list of options; dismisses with the chosen option id (None on Esc, if cancellable)."""

    DEFAULT_CSS = """
    ChoiceScreen { align: center middle; }
    #decision-box { width: 120; max-width: 95%; height: auto; max-height: 90%; border: thick $accent; background: $surface; padding: 1 2; }
    #decision-prompt { margin-bottom: 1; }
    .option { width: 100%; height: auto; min-height: 3; margin-bottom: 0; content-align: left middle; text-align: left; }
    """

    def __init__(self, prompt: str | Text, options: list[DecisionOption], cancellable: bool = False) -> None:
        super().__init__()
        self.prompt = prompt
        self.options = options
        self.cancellable = cancellable

    def compose(self) -> ComposeResult:
        with VerticalScroll(id="decision-box"):
            yield Static(self.prompt if isinstance(self.prompt, Text) else Text(self.prompt), id="decision-prompt")
            for i, o in enumerate(self.options):
                label = o.label if o.enabled else f"{o.label}  [{o.locked_reason}]"
                b = Button(Text(label), id=f"opt-{i}", classes="option", disabled=not o.enabled)
                if o.tip:
                    b.tooltip = o.tip  # its stress, and why
                yield b

    def on_button_pressed(self, event: Button.Pressed) -> None:
        idx = int((event.button.id or "opt-0").split("-")[1])
        self.dismiss(self.options[idx].id)

    def key_escape(self) -> None:
        if self.cancellable:
            self.dismiss(None)


class DecisionScreen(ChoiceScreen):
    """Shows one pending decision; dismisses with the chosen option id."""

    def __init__(self, decision: Decision) -> None:
        title = decision.payload.get("title")
        prompt: str | Text = decision.prompt
        if title:
            prompt = Text()
            prompt.append(f"{title}\n\n", style="bold")
            prompt.append(decision.prompt)
        super().__init__(prompt, decision.options)
        self.decision = decision


class ShatteringScreen(ModalScreen[str]):
    """A shattering event (01 "Staging the shattering"): no options, time stops, its own look.

    Dismissing it faster than a reader could read it is recorded, in the log only, as looking away.
    """

    DEFAULT_CSS = """
    ShatteringScreen { align: center middle; background: black; }
    #shatter-box { width: 72; max-width: 92%; height: auto; background: black; padding: 2 4; }
    #shatter-title { color: #8a8a8a; text-style: bold; margin-bottom: 2; width: 100%; text-align: center; }
    #shatter-text { color: #e8e8e8; margin-bottom: 2; }
    #shatter-continue { background: black; color: #8a8a8a; border: none; width: 100%; }
    """

    def __init__(self, decision: Decision) -> None:
        super().__init__()
        self.decision = decision
        self.threshold = float(decision.payload.get("looked_away_seconds", 2.0))
        self.opened = time.monotonic()

    def compose(self) -> ComposeResult:
        with Vertical(id="shatter-box"):
            yield Static(Text(str(self.decision.payload.get("title", ""))), id="shatter-title")
            yield Static(Text(self.decision.prompt), id="shatter-text")
            yield Button("Continue", id="shatter-continue")

    def on_mount(self) -> None:
        self.opened = time.monotonic()

    def _close(self) -> None:
        self.dismiss(LOOKED_AWAY if time.monotonic() - self.opened < self.threshold else SEEN)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self._close()

    def key_escape(self) -> None:
        self._close()


class DoktorvaterApp(App):
    TITLE = "Doktorvater"
    CSS = """
    #main { height: 1fr; }
    #character { width: 50; border: round $primary; padding: 0 1; }
    #tabs { width: 1fr; }
    #current-problem { border: round $secondary; padding: 0 1; height: auto; }
    #research-buttons { height: auto; }
    #research-buttons Button { margin-right: 1; }
    #problems { height: 1fr; }
    #alloc-grid { height: auto; }
    .alloc-row { height: 3; }
    .alloc-row Label { width: 18; padding-top: 1; }
    .alloc-row Input { width: 12; }
    #budget { padding: 1 0; }
    #student-buttons { height: auto; }
    #colleague-buttons { height: auto; }
    #colleague-buttons Button { margin-right: 1; }
    #student-buttons Button { margin-right: 1; }
    #students { height: 1fr; }
    #lineage { height: 1fr; }
    #literature-buttons { height: auto; }
    #literature { height: 1fr; }
    #paradigms { height: auto; max-height: 9; }
    #paradigm-buttons { height: auto; }
    #programs { height: auto; max-height: 12; }
    #program-detail-box { height: 1fr; border-top: solid ; }
    #journals { height: auto; max-height: 13; }
    #office-buttons { height: auto; }
    #offices-detail-box { height: 1fr; border-top: solid ; }
    """

    BINDINGS = [
        Binding("n", "next_term", "Next term"),
        Binding("a", "auto_advance", "Auto-advance"),
        Binding("escape", "stop", "Stop", show=False),
        Binding("s", "save", "Save"),
        Binding("l", "load", "Load"),
        Binding("r", "retire", "Retire"),
        Binding("c", "next_circle", "Circle"),
        Binding("v", "next_style", "Advising style"),
        Binding("minus", "fewer_choices", "Ask less", show=False),
        Binding("plus", "more_choices", "Ask more", show=False),
        Binding("q", "quit", "Quit"),
    ]

    def __init__(self, session: Session, save_path: Path = DEFAULT_SAVE) -> None:
        super().__init__()
        self.session = session
        self.save_path = save_path
        self._auto = False
        self._log_seen = 0
        self._showing_decision = False

    # --- layout ----------------------------------------------------------------
    def compose(self) -> ComposeResult:
        yield Header(show_clock=False)
        with Horizontal(id="main"):
            yield Static(id="character")
            with TabbedContent(id="tabs", initial="tab-research"):
                with TabPane("Research", id="tab-research"):
                    yield Static(id="current-problem")
                    with Horizontal(id="research-buttons"):
                        yield Button("Rush publication", id="rush", variant="warning")
                        yield Button("Read widely instead", id="read")
                        yield Button("Set out…", id="fieldwork")
                        yield Button("Equipment…", id="equipment")
                        yield Button("Petition for an institute…", id="institute")
                    yield Label("Open problems — select a row to work on it (progress on others is kept):")
                    yield DataTable(id="problems", cursor_type="row", zebra_stripes=True)
                with TabPane("Programs", id="tab-programs"):
                    yield DataTable(id="paradigms", cursor_type="row", zebra_stripes=True)
                    with Horizontal(id="paradigm-buttons"):
                        yield Button("Declare your stand…", id="stance")
                    yield DataTable(id="programs", cursor_type="row", zebra_stripes=True)
                    with VerticalScroll(id="program-detail-box"):
                        yield Static(id="program-detail")
                with TabPane("Results", id="tab-results"):
                    yield Label("Your results — select a held result to publish it:")
                    yield DataTable(id="findings", cursor_type="row", zebra_stripes=True)
                with TabPane("Allocation", id="tab-allocation"):
                    yield Label("Standing allocation of the time left after obligations (any numbers; they're normalized):")
                    with Vertical(id="alloc-grid"):
                        for a, label in render.ACTION_LABELS.items():
                            with Horizontal(classes="alloc-row"):
                                yield Label(label)
                                yield Input(id=f"alloc-{a.value}", restrict=r"[0-9.]*")
                    yield Button("Apply allocation", id="apply-alloc", variant="primary")
                    yield Static(id="budget")
                with TabPane("Students", id="tab-students"):
                    yield Static(id="students-header")
                    with Horizontal(id="student-buttons"):
                        yield Button("Assign problem…", id="assign", variant="primary")
                        yield Button("More attention", id="more-attention")
                        yield Button("Less attention", id="less-attention")
                    yield DataTable(id="students", cursor_type="row", zebra_stripes=True)
                with TabPane("Lineage", id="tab-lineage"):
                    yield Static(id="lineage-header")
                    yield DataTable(id="lineage", cursor_type="row", zebra_stripes=True)
                with TabPane("Literature", id="tab-literature"):
                    yield Static(id="literature-header")
                    with Horizontal(id="literature-buttons"):
                        yield Button("Stop replicating", id="stop-replication")
                    yield DataTable(id="literature", cursor_type="row", zebra_stripes=True)
                with TabPane("Reckoning", id="tab-reckoning"):
                    with VerticalScroll():
                        yield Static(id="reckoning")
                with TabPane("Colleagues", id="tab-colleagues"):
                    with Horizontal(id="colleague-buttons"):
                        yield Button("Invite onto your problem", id="invite", variant="primary")
                        yield Button("End collaboration", id="end-collab")
                    yield DataTable(id="colleagues", cursor_type="row", zebra_stripes=True)
                with TabPane("Universities", id="tab-universities"):
                    yield Static(id="universities-header")
                    yield DataTable(id="universities", cursor_type="row", zebra_stripes=True)
                with TabPane("Offices", id="tab-offices"):
                    yield Static(id="offices-header")
                    with Horizontal(id="office-buttons"):
                        yield Button("Give up an editorship…", id="resign")
                    yield DataTable(id="journals", cursor_type="row", zebra_stripes=True)
                    with VerticalScroll(id="offices-detail-box"):
                        yield Static(id="offices-detail")
                with TabPane("Log", id="tab-log"):
                    yield RichLog(id="log", wrap=True, markup=False)
        yield Footer()

    def on_mount(self) -> None:
        self.query_one("#problems", DataTable).add_columns(
            "Problem", "Importance≈", "Months left", "Yours", "Others", "Discipline", "Program", "Difficulty"
        )
        self.query_one("#paradigms", DataTable).add_columns(
            "Paradigm", "Fields", "Status", "Strain (your reading)", "Chairs converted", "Your stand"
        )
        self.query_one("#programs", DataTable).add_columns(
            "Program", "Fields", "Published", "Milestones", "Lineage stake", "Yours", "Health", "Known open"
        )
        self.query_one("#findings", DataTable).add_columns(
            "Status", "Problem", "Importance≈", "Confidence", "Tested", "Rivals (as heard)", "Type", "Completed", "Published"
        )
        self.query_one("#students", DataTable).add_columns(
            "Name", "Age", "Insight≈", "Rigor≈", "Breadth", "Charm", "Affinity", "Advised", "Attention",
            "Doctorate", "Funding", "Progress", "Problem"
        )
        self.query_one("#lineage", DataTable).add_columns(
            "Scholar", "Lived", "Position", "University", "Discipline", "School", "Affinity", "Prestige", "Contribution≈"
        )
        self.query_one("#literature", DataTable).add_columns(
            "Status", "Finding", "Your view", "Authors", "Published", "Venue", "Confidence", "Importance≈", "Tested", "Rests on",
            "Discipline"
        )
        self.query_one("#colleagues", DataTable).add_columns(
            "Name", "Age", "Position", "University", "Discipline", "Prestige", "Friendship", "Ideology", "Insight≈", "Rigor≈", "Traits"
        )
        self.query_one("#journals", DataTable).add_columns(
            "Journal", "Fields", "Since", "Editor", "Reputation", "Printed", "Leaning"
        )
        self.query_one("#universities", DataTable).add_columns(
            "University", "Discipline", "Prestige", "Chairs", "Vacant", "Holders"
        )
        self.refresh_all(full=True)
        self.fill_allocation_inputs()
        self.call_after_refresh(self.handle_pending)

    # --- refresh -------------------------------------------------------------------
    @property
    def view_(self) -> PlayerView:
        return self.session.view(log_tail=None)

    def refresh_all(self, full: bool = True) -> None:
        v = self.view_
        if v.game_over and not getattr(self, "_showed_reckoning", False):
            self._showed_reckoning = True
            self.call_after_refresh(lambda: setattr(self.query_one("#tabs", TabbedContent), "active", "tab-reckoning"))
        self.sub_title = f"{v.date_label}" + (f" — game over ({v.game_over})" if v.game_over else "")
        panel = self.query_one("#character", Static)
        panel.update(render.character_panel(v))
        from doktorvater.engine import background_text, trait_text

        c = self.session.content  # hover: what the background and traits do
        panel.tooltip = "\n\n".join(
            [f"{v.player.background.replace('_', ' ').capitalize()}: {background_text(c, v.player.background)}"]
            + [f"{c.traits[t].name if t in c.traits else t}: {trait_text(c, t)}" for t in v.player.traits])
        self.query_one("#current-problem", Static).update(render.current_problem_text(v))
        self.query_one("#budget", Static).update(render.budget_text(v))
        rush = self.query_one("#rush", Button)
        rush.disabled = not self._can_rush(v)
        rush.tooltip = v.player.rush_stress
        self.query_one("#read", Button).disabled = v.player.current_problem_id is None or not v.player.alive
        self.query_one("#equipment", Button).disabled = v.workshop is None or v.game_over is not None
        self.query_one("#institute", Button).disabled = (
            v.workshop is None or v.game_over is not None or v.workshop.petition_locked_reason is not None
        )
        self._append_log(v)
        if full:
            self._fill_problems(v)
            self._fill_paradigms(v)
            self._fill_programs(v)
            self._fill_findings(v)
            self._fill_students(v)
            self._fill_lineage(v)
            self._fill_literature(v)
            self.query_one("#reckoning", Static).update(render.reckoning_text(v))
            self._fill_colleagues(v)
            self._fill_universities(v)
            self._fill_offices(v)

    def _can_rush(self, v: PlayerView) -> bool:
        pid = v.player.current_problem_id
        if not pid or v.game_over or v.player.joined_lead:
            return False
        return v.problems[pid].player_progress >= self.session.content.balance.research.rush_threshold

    def _append_log(self, v: PlayerView) -> None:
        log = self.query_one("#log", RichLog)
        for e in v.log[self._log_seen:]:
            style = {
                "publication": "green", "scooped": "bold red", "death": "bright_magenta", "milestone": "bold cyan",
                "refutation": "red", "replication": "yellow", "institution": "blue", "discovery": "cyan", "paradigm": "magenta",
                "office": "bright_blue",
            }.get(e.kind, "")
            log.write(Text(f"{render.term_label(e.term_index)}  {e.text}", style=style))
        self._log_seen = len(v.log)

    def _fill_problems(self, v: PlayerView) -> None:
        table = self.query_one("#problems", DataTable)
        table.clear()
        rows = [p for p in v.problems.values() if p.attemptable or (p.needs_equipment and not p.closed)]
        rows.sort(key=lambda p: (p.id != v.player.current_problem_id, -p.player_progress, -p.importance_estimate))
        for p in rows:
            others = ", ".join(f"{v.characters[c].name.split()[-1]} {f:.0%}" for c, f in p.rumors.items())
            marker = "▶ " if p.id == v.player.current_problem_id else ""
            name = Text(marker + p.name)
            if p.founds:
                name.append(f"  ★ founds {p.founds}", style="magenta")
            elif p.anomaly_of and not p.closed:
                name.append("  ◆ anomaly", style="magenta")
            if p.prize and not p.closed:
                name.append("  § prize", style="yellow")
            if p.fieldwork:
                name.append("  ⚑ field", style="cyan")
            if p.needs_equipment:
                name = Text(f"{p.name}  [needs {', '.join(p.needs_equipment)}]", style="dim")
            table.add_row(
                name,
                f"{p.importance_estimate:.1f}",
                "—" if p.player_months_left is None else f"{max(0, p.player_months_left):.0f}",
                f"{p.player_progress:.0%}" if p.player_progress else "",
                others,
                p.discipline_id,
                p.program_name,
                f"{p.difficulty:.1f}",
                key=p.id,
            )

    def _fill_programs(self, v: PlayerView) -> None:
        table = self.query_one("#programs", DataTable)
        row = table.cursor_row
        table.clear()
        for pr in sorted(v.programs.values(), key=lambda x: (-x.lineage_stake, x.name)):
            nxt = pr.milestones[pr.milestones_reached] if pr.milestones_reached < len(pr.milestones) else None
            table.add_row(
                pr.name,
                ", ".join(d[:4] for d in pr.discipline_ids),
                str(pr.published),
                f"{pr.milestones_reached}/{len(pr.milestones)}" + (f" → {nxt}" if nxt else ""),
                render.stake_text(pr.lineage_stake),
                f"{pr.player_stake:.0%}" if pr.player_stake else "",
                render.health_text(pr.health),
                str(pr.known_open),
                key=pr.id,
            )
        if v.programs:
            table.move_cursor(row=min(row, len(v.programs) - 1))
        self._show_program(v, self._selected_program())

    def _fill_paradigms(self, v: PlayerView) -> None:
        table = self.query_one("#paradigms", DataTable)
        row = table.cursor_row
        table.clear()
        order = {"challenging": 0, "reigning": 1, "adopted": 1, "dormant": 2, "superseded": 3}
        shown = [pv for pv in v.paradigms if pv.status != "dormant" or pv.hinge]
        for pv in sorted(shown, key=lambda x: (order[x.status], x.name)):
            table.add_row(
                pv.name,
                ", ".join(d[:4] for d in pv.disciplines),
                render.paradigm_status_text(pv),
                render.strain_text(pv.strain_label),
                f"{pv.converts}/{pv.chairs}" if pv.status == "challenging" else "",
                Text(pv.player_stance or "", style=render.STANCE_STYLE.get(pv.player_stance or "", "")),
                key=pv.id,
            )
        if shown:
            table.move_cursor(row=min(row, len(shown) - 1))
        self.query_one("#stance", Button).disabled = not any(pv.can_declare for pv in v.paradigms)

    def _show_paradigm(self, v: PlayerView, paradigm_id: str | None) -> None:
        pv = next((x for x in v.paradigms if x.id == paradigm_id), None)
        if pv is not None:
            self.query_one("#program-detail", Static).update(render.paradigm_detail(v, pv))

    def _offer_stance(self) -> None:
        v = self.view_
        open_ = [pv for pv in v.paradigms if pv.can_declare]
        if not open_:
            return
        table = self.query_one("#paradigms", DataTable)
        sel = table.coordinate_to_cell_key(table.cursor_coordinate).row_key.value if table.row_count else None
        pv = next((x for x in open_ if x.id == sel), open_[0])
        prompt = (f"{pv.name} challenges {pv.challenges}: {pv.converts} of {pv.chairs} chairs have converted. "
                  f"Your stand now: {pv.player_stance or 'undeclared'}. Early converts are paid when it wins; those "
                  f"still resisting then lose standing; your students in chairs lean your way. (Esc to cancel)")
        options = [DecisionOption(id="converts", label=f"Convert to {pv.name}"),
                   DecisionOption(id="waits", label="Wait and see"),
                   DecisionOption(id="resists", label=f"Defend {pv.challenges}")]

        def done(choice: str | None) -> None:
            if choice in ("converts", "waits", "resists"):
                self._command(DeclareStance(paradigm_id=pv.id, stance=choice))

        self.push_screen(ChoiceScreen(prompt, options, cancellable=True), done)

    def _selected_program(self) -> str | None:
        table = self.query_one("#programs", DataTable)
        if table.row_count == 0:
            return None
        return table.coordinate_to_cell_key(table.cursor_coordinate).row_key.value

    def _show_program(self, v: PlayerView, program_id: str | None) -> None:
        pr = v.programs.get(program_id or "")
        self.query_one("#program-detail", Static).update(render.program_detail(v, pr) if pr else "")

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        if event.data_table.id == "programs" and event.row_key is not None:
            self._show_program(self.view_, event.row_key.value)
        elif event.data_table.id == "paradigms" and event.row_key is not None:
            self._show_paradigm(self.view_, event.row_key.value)

    def _fill_findings(self, v: PlayerView) -> None:
        table = self.query_one("#findings", DataTable)
        table.clear()
        mine = [f for f in v.findings.values() if v.player.id in f.authors]
        for f in sorted(mine, key=lambda f: -f.completed_term):
            status = ("HELD" if f.held else "in press" if f.in_press else "withdrawn" if f.withdrawn
                      else "scooped" if f.scooped else "REFUTED" if f.refuted else "published")
            if f.rushed:
                status += " (rushed)"
            rivals = ""
            if f.held:
                pv = v.problems.get(f.problem_id)
                heard = pv.rumors if pv else {}
                rivals = ", ".join(
                    f"{v.characters[c].name.split()[-1]} ~{frac:.0%}"
                    for c, frac in sorted(heard.items(), key=lambda kv: -kv[1])
                ) or "none known"
            table.add_row(
                Text(status, style="bold yellow") if f.held else status,
                f.problem_name,
                f"{f.importance_estimate:.2f}",
                f"{f.confidence:.0%}",
                render.tested_text(f) if f.published_term is not None else "",
                Text(rivals, style="red") if f.held and any(
                    frac >= 0.8 for frac in (v.problems[f.problem_id].rumors.values() if f.problem_id in v.problems else [])
                ) else rivals,
                f.type,
                render.term_label(f.completed_term),
                render.term_label(f.published_term) if f.published_term is not None else "",
                key=f.id,
            )

    def _fill_students(self, v: PlayerView) -> None:
        self.query_one("#students-header", Static).update(render.students_header(v))
        table = self.query_one("#students", DataTable)
        row = table.cursor_row
        table.clear()
        team = {m.id for m in v.player.team}
        for s in v.students:
            ins, rig = s.estimates.get("insight"), s.estimates.get("rigor")
            if s.terms_until_eligible > 0:
                n = s.terms_until_eligible
                doctorate = f"in {n} term{'s' if n != 1 else ''}" + ("" if s.has_publication else ", needs a result")
            else:
                doctorate = "ready" if s.has_publication else f"needs a result ({s.terms_until_gives_up} terms left)"
            table.add_row(
                s.name,
                str(s.age),
                f"{ins.mean:.0f} ± {ins.sd:.0f}" if ins else "?",
                f"{rig.mean:.0f} ± {rig.sd:.0f}" if rig else "?",
                f"{s.stats_visible['breadth']:.1f}",
                f"{s.stats_visible['charm']:.1f}",
                Text(f"{s.affinity:.0f}", style="red" if s.affinity < 40 else "green"),
                f"{s.advised_months_last_term:.2f} mo",
                f"×{s.advising_weight:g}",
                doctorate,
                "own means" if s.self_funded else "stipend",
                f"{s.progress:.0%}" if s.current_problem_id and s.id not in team else "",
                Text("your hands", style="cyan") if s.id in team else (s.current_problem_name or "—"),
                key=s.id,
            )
        if v.students:
            table.move_cursor(row=min(row, len(v.students) - 1))

    def _fill_lineage(self, v: PlayerView) -> None:
        self.query_one("#lineage-header", Static).update(render.lineage_header(v))
        table = self.query_one("#lineage", DataTable)
        table.clear()
        for n in v.lineage:
            marker = "▶ " if n.is_player else "◆ " if n.was_player else ""
            style = "bold" if n.is_player else "dim" if not n.alive else ""
            lived = f"{n.birth_year}–{n.death_year}" if n.death_year else f"b. {n.birth_year}"
            table.add_row(
                Text("  " * n.depth + marker + n.name, style=style),
                lived,
                (n.career or n.occupation or n.position.value).lower() if n.alive else "†",
                n.university or "—",
                n.discipline_id,
                Text("" if n.school in (None, "your school") else n.school,
                     style="red" if n.school and ("hostile" in n.school or "apostate" in n.school) else "dim"),
                "" if n.depth == 0 else f"{n.affinity_to_advisor:.0f}",
                f"{n.prestige:.0f}",
                f"{n.estimated_contribution:.1f}" if n.estimated_contribution else "",
                key=n.id,
            )

    def _fill_literature(self, v: PlayerView) -> None:
        self.query_one("#literature-header", Static).update(render.literature_header(v))
        self.query_one("#stop-replication", Button).disabled = v.player.replicating_finding_id is None
        table = self.query_one("#literature", DataTable)
        table.clear()
        in_lineage = {n.id for n in v.lineage}
        rows = [
            f for f in v.findings.values()
            if f.published_term is not None
            and (f.discipline_id == v.player.discipline_id or any(a in in_lineage for a in f.authors))
        ]
        rows.sort(key=lambda f: -(f.published_term or 0))
        for f in rows[:400]:
            if f.refuted:
                status = Text("refuted", style="red")
            elif f.id == v.player.replicating_finding_id:
                status = Text("replicating", style="cyan")
            elif any(a in in_lineage for a in f.authors):
                status = Text("lineage", style="green")
            else:
                status = ""
            conf_style = "red" if f.confidence < 0.3 else "yellow" if f.confidence < 0.6 else ""
            rests = [v.findings[d].problem_name for d in f.depends_on if d in v.findings]
            table.add_row(
                status,
                f.problem_name + (" (core)" if f.core else ""),
                Text(f.my_doubt or "", style="yellow"),
                ", ".join(n.split()[-1] for n in f.author_names),
                render.term_label(f.published_term or 0),
                render.venue_text(f.venue),
                Text(f"{f.confidence:.0%}", style=conf_style),
                f"{f.importance_estimate:.2f}",
                render.tested_text(f),
                "; ".join(rests),
                f.discipline_id,
                key=f.id,
            )

    def _fill_offices(self, v: PlayerView) -> None:
        o = v.offices
        if o is None:
            return
        self.query_one("#offices-header", Static).update(render.offices_header(v))
        self.query_one("#resign", Button).disabled = not any(j.player_editor for j in o.journals) or v.game_over is not None
        table = self.query_one("#journals", DataTable)
        table.clear()
        for j in o.journals:
            editor = Text(j.editor or "—", style="bold cyan" if j.player_editor else "")
            table.add_row(
                Text(j.name, style="bold") if j.player_editor else j.name,
                ", ".join(d[:4] for d in j.disciplines),
                str(j.founded),
                editor,
                f"{j.reputation:.0f}",
                str(j.printed),
                Text(j.leaning or "", style="magenta"),
                key=j.id,
            )
        self.query_one("#offices-detail", Static).update(render.offices_detail(v))

    def _offer_resign(self) -> None:
        o = self.view_.offices
        mine = [j for j in (o.journals if o else []) if j.player_editor]
        if not mine:
            return
        options = [DecisionOption(id=j.id, label=f"Give up the {j.name}") for j in mine]

        def done(choice: str | None) -> None:
            if choice:
                self._command(ResignEditorship(journal_id=choice))

        self.push_screen(ChoiceScreen("Give up which editorship? The next best-placed colleague takes it. (Esc to cancel)",
                                      options, cancellable=True), done)

    def _offer_replication(self, finding_id: str) -> None:
        v = self.view_
        f = v.findings[finding_id]
        if f.refuted or v.player.id in f.authors:
            self.notify("You can't replicate that.", severity="warning")
            return
        current = ""
        if v.player.replicating_finding_id:
            cur = v.findings.get(v.player.replicating_finding_id)
            current = f" This replaces your replication of “{cur.problem_name}”." if cur else ""
        prompt = (
            f"Replicate {', '.join(f.author_names)}’s “{f.problem_name}” (confidence {f.confidence:.0%}, importance ≈ "
            f"{f.importance_estimate:.2f})? It takes 2–4 of your research-months before anything else. A failure to "
            f"reproduce it will cost them confidence and cost you their friendship.{current} (Esc to cancel)"
        )
        options = [DecisionOption(id="yes", label="Replicate it"), DecisionOption(id="no", label="Never mind")]

        def done(choice: str | None) -> None:
            if choice == "yes":
                self._command(StartReplication(finding_id=finding_id))

        self.push_screen(ChoiceScreen(prompt, options, cancellable=True), done)

    def _offer_fieldwork(self) -> None:
        """Set out for the current problem, if it needs the field (10, M11.3)."""
        v = self.view_
        pr = v.problems.get(v.player.current_problem_id or "")
        if pr is None or pr.fieldwork is None:
            self.notify("Your current problem needs no fieldwork.", severity="warning")
            return
        if v.player.away_problem_id == pr.id:
            if v.player.joined_lead:
                self.notify("You are in someone else's party; you come home with them.", severity="warning")
                return
            opts = [DecisionOption(id="home", label="Come home now (your progress is kept)"),
                    DecisionOption(id="stay", label="Stay in the field")]
            self.push_screen(ChoiceScreen(v.player.away or "You are in the field.", opts, cancellable=True),
                             lambda ch: self._command(ComeHome()) if ch == "home" else None)
            return
        if pr.fieldwork_blocked:
            self.notify(f"You can't set out: {pr.fieldwork_blocked}.", severity="warning")
            return
        options = [DecisionOption(id="alone", label="Go alone")]
        if len(v.students) > 1:
            options.append(DecisionOption(id="all", label=f"Take all {len(v.students)} of your students"))
        options += [DecisionOption(id=s.id, label=f"Take {s.name}") for s in v.students]
        prompt = (f"Set out for {pr.name}? {pr.fieldwork[0].upper()}{pr.fieldwork[1:]}. You stay until the work is "
                  f"done or your money runs out, or until you choose to come home. While away you give no "
                  f"lectures (and earn no lecture fees), hold no offices and advise nobody at home; letters count for less. A professor needs "
                  f"leave: favor with the ministry, or it costs standing. Students who come along learn fast, grow "
                  f"close and share the dangers. (Esc to cancel)")

        def done(choice: str | None) -> None:
            if choice is None:
                return
            ids = [] if choice == "alone" else [s.id for s in v.students] if choice == "all" else [choice]
            self._command(StartFieldwork(problem_id=pr.id, student_ids=ids))

        self.push_screen(ChoiceScreen(prompt, options, cancellable=True), done)

    def _offer_equipment(self) -> None:
        w = self.view_.workshop
        if w is None:
            return
        options = []
        for o in w.offers:
            serves = ", ".join(o.program_names)
            if o.next_cost is None:
                label = f"{o.name}: level {o.level} of {o.max_level} (serves {serves})"
            else:
                label = (f"{o.name}: level {o.level} → {o.level + 1} for {o.next_cost:,.0f} marks "
                         f"(+{o.per_level:.0%} on {serves}; upkeep {o.upkeep_per_level:,.0f} a level a year)")
            options.append(DecisionOption(id=o.kind_id, label=label, enabled=o.locked_reason is None,
                                          locked_reason=o.locked_reason))
        insts = f" Institutes here: {', '.join(w.institutes)}." if w.institutes else ""
        prompt = (f"Apparatus at {w.university_name}. It belongs to the university: it speeds research on the "
                  f"programs it serves, some questions can't be attempted without it, and it stays behind if you "
                  f"move. The university pays upkeep from its apparatus fund; unpaid apparatus decays.{insts} "
                  f"Buy the next level out of your own pocket? (Esc to cancel)")

        def done(kind_id: str | None) -> None:
            if kind_id is not None:
                self._command(BuyEquipment(kind_id=kind_id))

        self.push_screen(ChoiceScreen(prompt, options, cancellable=True), done)

    def _offer_petition(self) -> None:
        w = self.view_.workshop
        if w is None or w.petition_locked_reason is not None:
            return
        prompt = (f"Petition the ministry for a {w.institute_name} at {w.university_name}? It costs "
                  f"{w.petition_prestige:.0f} prestige whatever the answer. Your chance, given your Respectability, "
                  f"favor and influence and the state's generosity: about {w.petition_chance:.0%}. An institute brings "
                  f"apparatus, a yearly budget toward its upkeep, and salaried assistant posts that keep your doctors "
                  f"in academia while they wait for a chair. (Esc to cancel)")
        options = [DecisionOption(id="yes", label="Petition the ministry"), DecisionOption(id="no", label="Not now")]

        def done(choice: str | None) -> None:
            if choice == "yes":
                self._command(PetitionInstitute())

        self.push_screen(ChoiceScreen(prompt, options, cancellable=True), done)

    def _selected_student(self) -> str | None:
        table = self.query_one("#students", DataTable)
        if table.row_count == 0:
            self.notify("You have no students.", severity="warning")
            return None
        return table.coordinate_to_cell_key(table.cursor_coordinate).row_key.value

    def _assign_problem(self, student_id: str) -> None:
        v = self.view_
        s = next(s for s in v.students if s.id == student_id)
        disc = v.characters[student_id].discipline_id
        mine = v.player.current_problem_id
        open_ = [p for p in v.problems.values() if not p.closed and p.id != s.current_problem_id and p.id != mine
                 and not p.needs_equipment]
        open_.sort(key=lambda p: (p.discipline_id != disc, -p.importance_estimate))
        open_ = sorted(open_[:15], key=lambda p: (p.program_name, -p.importance_estimate))  # grouped by program
        options = []
        if mine is not None and mine in v.problems and not any(m.id == student_id for m in v.player.team):
            options.append(DecisionOption(
                id=mine, label=f"▶ Your own problem, “{v.problems[mine].name}”: work as your hands. Their months add to "
                               f"yours (more so in experimental fields, and with Rigor); they share the credit you give them.",
            ))
        for p in open_:
            others = ", ".join(f"{v.characters[c].name.split()[-1]} {f:.0%}" for c, f in p.rumors.items() if c != student_id)
            options.append(DecisionOption(
                id=p.id,
                label=f"{p.name} · {p.program_name} · importance ≈ {p.importance_estimate:.1f}, difficulty {p.difficulty:.1f}"
                + (f" · also on it: {others}" if others else ""),
            ))

        def done(pid: str | None) -> None:
            if pid is not None:
                self._command(AssignStudentProblem(student_id=student_id, problem_id=pid))

        self.push_screen(ChoiceScreen(f"Set {s.name} to work on (Esc to cancel):", options, cancellable=True), done)

    def _fill_colleagues(self, v: PlayerView) -> None:
        table = self.query_one("#colleagues", DataTable)
        table.clear()
        people = [c for c in v.characters.values() if c.alive and c.id != v.player.id
                  and (c.position.value != "none" or c.career)]  # scholars, in the universities or in a career
        team = {m.id for m in v.player.team}
        for c in sorted(people, key=lambda c: (c.id not in team, -c.prestige)):
            ins, rig = c.estimates.get("insight"), c.estimates.get("rigor")
            table.add_row(
                Text("⚒ " + c.name, style="bold cyan") if c.id in team else c.name,
                str(c.age),
                (c.career or c.occupation or c.position.value).lower(),
                v.universities[c.university_id].name if c.university_id else "—",
                c.discipline_id,
                f"{c.prestige:.0f}",
                render.friendship_text(v.friendships.get(c.id, 0.0)),
                c.ideology.replace("_", " "),
                f"{ins.mean:.0f} ± {ins.sd:.0f}" if ins else "?",
                f"{rig.mean:.0f} ± {rig.sd:.0f}" if rig else "?",
                ", ".join(c.traits),
                key=c.id,
            )

    def _fill_universities(self, v: PlayerView) -> None:
        self.query_one("#universities-header", Static).update(render.universities_header(v))
        table = self.query_one("#universities", DataTable)
        table.clear()
        for u in v.universities.values():
            for d in sorted(u.prestige_by_discipline):
                chairs = [ch for ch in u.chairs if ch.discipline_id == d]
                full = sum(ch.rank == "ordinarius" for ch in chairs)
                holders = [v.characters[ch.holder_id].name for ch in chairs if ch.holder_id in v.characters]
                vacant = [vac for vac in v.vacancies if vac.university_id == u.id and vac.discipline_id == d]
                table.add_row(
                    u.name, d, f"{u.prestige_by_discipline[d]:.0f}",
                    f"{full} + {len(chairs) - full} extr." if len(chairs) > full else str(full),
                    str(len(vacant)) if vacant else "",
                    ", ".join(holders),
                    key=f"{u.id}:{d}",
                )

    def fill_allocation_inputs(self) -> None:
        alloc = self.view_.player.allocation
        for a in ActionType:
            self.query_one(f"#alloc-{a.value}", Input).value = f"{alloc.get(a, 0.0) * 100:.0f}"

    # --- decisions -----------------------------------------------------------------
    def handle_pending(self) -> None:
        """Show the next pending decision, if any."""
        if self._showing_decision:
            return
        v = self.session.view(log_tail=0)
        if not v.pending_decisions:
            return
        decision = v.pending_decisions[0]
        self._showing_decision = True

        def done(option_id: str | None) -> None:
            self._showing_decision = False
            if option_id is not None:
                self._command(ResolveDecision(decision_id=decision.id, option_id=option_id))
            self.handle_pending()

        screen = ShatteringScreen(decision) if decision.kind == SHATTERING else DecisionScreen(decision)
        self.push_screen(screen, done)

    def _command(self, cmd) -> bool:
        try:
            self.session.command(cmd)
        except CommandError as e:
            self.notify(str(e), severity="error")
            return False
        self.refresh_all(full=True)
        return True

    # --- actions -------------------------------------------------------------------
    def action_next_term(self) -> None:
        if self._auto:
            return
        if not self.session.can_advance:
            self._explain_blocked()
            return
        self.session.advance(1)
        self.refresh_all(full=True)
        self.handle_pending()

    def action_auto_advance(self) -> None:
        if self._auto:
            self._auto = False
            return
        if not self.session.can_advance:
            self._explain_blocked()
            return
        self.run_auto()

    def action_stop(self) -> None:
        self._auto = False

    @work(exclusive=True)
    async def run_auto(self) -> None:
        self._auto = True
        self.notify("Auto-advancing until something needs you (press a or Esc to stop).")
        while self._auto and self.session.can_advance:
            self.session.advance(1)
            self.refresh_all(full=False)
            await asyncio.sleep(0.03)
        self._auto = False
        self.refresh_all(full=True)
        self.handle_pending()

    def _explain_blocked(self) -> None:
        v = self.session.view(log_tail=0)
        if v.game_over:
            self.notify(f"The game is over ({v.game_over}).", severity="warning")
        elif v.pending_decisions:
            self.handle_pending()

    def action_save(self) -> None:
        self.session.save(self.save_path)
        self.notify(f"Saved to {self.save_path}.")

    def action_load(self) -> None:
        if not self.save_path.exists():
            self.notify(f"No save at {self.save_path}.", severity="warning")
            return
        self._auto = False
        self.session = Session.load(self.save_path, self.session.content)
        self._log_seen = 0
        self.query_one("#log", RichLog).clear()
        self.refresh_all(full=True)
        self.fill_allocation_inputs()
        self.notify(f"Loaded {self.save_path}.")
        self.handle_pending()

    # --- widget events ---------------------------------------------------------------
    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        key = event.row_key.value
        if event.data_table.id == "problems" and key:
            self._command(ChooseProblem(problem_id=key))
        elif event.data_table.id == "literature" and key:
            self._offer_replication(key)
        elif event.data_table.id == "findings" and key:
            f = self.view_.findings.get(key)
            if f is not None and f.held:
                self._command(PublishFinding(finding_id=key))

    def action_next_circle(self) -> None:
        """D2.2: cycle where your cultivation months go (none, then each open circle)."""
        from doktorvater.engine import SetCircle

        p = self.session.view(log_tail=0).player
        ids: list[str | None] = [None] + [c.id for c in p.circles if c.locked is None]
        nxt = ids[(ids.index(p.circle) + 1) % len(ids)] if p.circle in ids else ids[0]
        if self._command(SetCircle(circle_id=nxt)):
            name = next((c.name for c in p.circles if c.id == nxt), "none in particular")
            self.notify(f"Circle: {name}.")

    def action_next_style(self) -> None:
        """D5.1: cycle the advising style."""
        from doktorvater.engine import SetAdvisingStyle

        p = self.session.view(log_tail=0).player
        ids = [s[0] for s in p.advising_styles]
        if not ids:
            return
        nxt = ids[(ids.index(p.advising_style) + 1) % len(ids)] if p.advising_style in ids else ids[0]
        if self._command(SetAdvisingStyle(style_id=nxt)):
            name, desc = next((s[1], s[2]) for s in p.advising_styles if s[0] == nxt)
            self.notify(f"Advising style: {name}. {desc}")

    def action_fewer_choices(self) -> None:
        self._prompt_cap(-1)

    def action_more_choices(self) -> None:
        self._prompt_cap(+1)

    def _prompt_cap(self, step: int) -> None:
        """D1.5: how many choices a term reach you (2..5); the rest are settled and listed in the chronicle."""
        from doktorvater.engine import SetPromptCap

        cap = max(2, min(5, self.session.view(log_tail=0).prompt_cap + step))
        if self._command(SetPromptCap(cap=cap)):
            self.notify(f"At most {cap} choices a term will be put to you.")

    def action_retire(self) -> None:
        if self._auto or self._showing_decision:
            return
        if self._command(Retire()):
            self.handle_pending()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id in ("assign", "more-attention", "less-attention"):
            sid = self._selected_student()
            if sid is None:
                return
            if event.button.id == "assign":
                self._assign_problem(sid)
            else:
                s = next(s for s in self.view_.students if s.id == sid)
                w = s.advising_weight * (2 if event.button.id == "more-attention" else 0.5)
                self._command(SetAdvisingWeight(student_id=sid, weight=min(8.0, max(0.125, w))))
            return
        if event.button.id == "stop-replication":
            self._command(StopReplication())
            return
        if event.button.id in ("invite", "end-collab"):
            table = self.query_one("#colleagues", DataTable)
            if table.row_count == 0:
                return
            cid = table.coordinate_to_cell_key(table.cursor_coordinate).row_key.value
            self._command(InviteCollaborator(character_id=cid) if event.button.id == "invite"
                          else EndCollaboration(character_id=cid))
            return
        if event.button.id == "fieldwork":
            self._offer_fieldwork()
            return
        if event.button.id == "equipment":
            self._offer_equipment()
        if event.button.id == "stance":
            self._offer_stance()
            return
        if event.button.id == "resign":
            self._offer_resign()
            return
        if event.button.id == "institute":
            self._offer_petition()
            return
        if event.button.id == "rush":
            self._command(RushPublication())
        elif event.button.id == "read":
            self._command(ChooseProblem(problem_id=None))
        elif event.button.id == "apply-alloc":
            alloc = {}
            for a in ActionType:
                raw = self.query_one(f"#alloc-{a.value}", Input).value.strip() or "0"
                try:
                    alloc[a] = float(raw)
                except ValueError:
                    self.notify(f"Not a number: {raw!r}", severity="error")
                    return
            if self._command(SetAllocation(allocation=alloc)):
                self.fill_allocation_inputs()
                self.notify("Allocation applied.")
