"""Minimal terminal UI (Textual). A thin layer over ``engine.Session``.

The UI never touches the GameState: it reads ``session.view()`` and acts
through commands, so hidden information cannot leak into the display.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

from rich.text import Text
from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, DataTable, Footer, Header, Input, Label, RichLog, Static, TabbedContent, TabPane

from doktorvater.engine import (
    ChooseProblem,
    CommandError,
    PublishFinding,
    ResolveDecision,
    RushPublication,
    Session,
    SetAllocation,
)
from doktorvater.engine.model import ActionType, Decision
from doktorvater.engine.view import PlayerView

from . import render

DEFAULT_SAVE = Path("saves") / "quicksave.json"


class DecisionScreen(ModalScreen[str]):
    """Shows one pending decision; dismisses with the chosen option id."""

    DEFAULT_CSS = """
    DecisionScreen { align: center middle; }
    #decision-box { width: 90; height: auto; max-height: 90%; border: thick $accent; background: $surface; padding: 1 2; }
    #decision-prompt { margin-bottom: 1; }
    .option { width: 100%; margin-bottom: 0; }
    .locked { color: $text-muted; }
    """

    def __init__(self, decision: Decision) -> None:
        super().__init__()
        self.decision = decision

    def compose(self) -> ComposeResult:
        with VerticalScroll(id="decision-box"):
            yield Static(Text(self.decision.prompt), id="decision-prompt")
            for i, o in enumerate(self.decision.options):
                label = o.label if o.enabled else f"{o.label}  [{o.locked_reason}]"
                yield Button(label, id=f"opt-{i}", classes="option", disabled=not o.enabled)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        idx = int((event.button.id or "opt-0").split("-")[1])
        self.dismiss(self.decision.options[idx].id)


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
    """

    BINDINGS = [
        Binding("n", "next_term", "Next term"),
        Binding("a", "auto_advance", "Auto-advance"),
        Binding("escape", "stop", "Stop", show=False),
        Binding("s", "save", "Save"),
        Binding("l", "load", "Load"),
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
                    yield Label("Open problems — select a row to work on it (progress on others is kept):")
                    yield DataTable(id="problems", cursor_type="row", zebra_stripes=True)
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
                with TabPane("Colleagues", id="tab-colleagues"):
                    yield DataTable(id="colleagues", cursor_type="row", zebra_stripes=True)
                with TabPane("Log", id="tab-log"):
                    yield RichLog(id="log", wrap=True, markup=False)
        yield Footer()

    def on_mount(self) -> None:
        self.query_one("#problems", DataTable).add_columns(
            "Problem", "Importance≈", "Months left", "Yours", "Others", "Discipline", "Program", "Difficulty"
        )
        self.query_one("#findings", DataTable).add_columns(
            "Status", "Problem", "Type", "Importance≈", "Confidence", "Completed", "Published"
        )
        self.query_one("#colleagues", DataTable).add_columns(
            "Name", "Age", "Position", "University", "Discipline", "Prestige", "Insight≈", "Rigor≈", "Traits"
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
        self.sub_title = f"{v.date_label}" + (f" — game over ({v.game_over})" if v.game_over else "")
        self.query_one("#character", Static).update(render.character_panel(v))
        self.query_one("#current-problem", Static).update(render.current_problem_text(v))
        self.query_one("#budget", Static).update(render.budget_text(v))
        self.query_one("#rush", Button).disabled = not self._can_rush(v)
        self.query_one("#read", Button).disabled = v.player.current_problem_id is None or not v.player.alive
        self._append_log(v)
        if full:
            self._fill_problems(v)
            self._fill_findings(v)
            self._fill_colleagues(v)

    def _can_rush(self, v: PlayerView) -> bool:
        pid = v.player.current_problem_id
        if not pid or v.game_over:
            return False
        return v.problems[pid].player_progress >= self.session.content.balance.research.rush_threshold

    def _append_log(self, v: PlayerView) -> None:
        log = self.query_one("#log", RichLog)
        for e in v.log[self._log_seen:]:
            style = {"publication": "green", "scooped": "bold red", "death": "bright_magenta", "milestone": "bold cyan"}.get(e.kind, "")
            log.write(Text(f"{render.term_label(e.term_index)}  {e.text}", style=style))
        self._log_seen = len(v.log)

    def _fill_problems(self, v: PlayerView) -> None:
        table = self.query_one("#problems", DataTable)
        table.clear()
        rows = [p for p in v.problems.values() if p.attemptable]
        rows.sort(key=lambda p: (p.id != v.player.current_problem_id, -p.player_progress, -p.importance_estimate))
        for p in rows:
            others = ", ".join(f"{v.characters[c].name.split()[-1]} {f:.0%}" for c, f in p.rumors.items())
            marker = "▶ " if p.id == v.player.current_problem_id else ""
            table.add_row(
                marker + p.name,
                f"{p.importance_estimate:.1f}",
                "—" if p.player_months_left is None else f"{max(0, p.player_months_left):.0f}",
                f"{p.player_progress:.0%}" if p.player_progress else "",
                others,
                p.discipline_id,
                p.program_name,
                f"{p.difficulty:.1f}",
                key=p.id,
            )

    def _fill_findings(self, v: PlayerView) -> None:
        table = self.query_one("#findings", DataTable)
        table.clear()
        mine = [f for f in v.findings.values() if v.player.id in f.authors]
        for f in sorted(mine, key=lambda f: -f.completed_term):
            status = "HELD" if f.held else "scooped" if f.scooped else "published"
            if f.rushed:
                status += " (rushed)"
            table.add_row(
                status,
                f.problem_name,
                f.type,
                f"{f.importance_estimate:.2f}",
                f"{f.confidence:.0%}",
                render.term_label(f.completed_term),
                render.term_label(f.published_term) if f.published_term is not None else "",
                key=f.id,
            )

    def _fill_colleagues(self, v: PlayerView) -> None:
        table = self.query_one("#colleagues", DataTable)
        table.clear()
        people = [c for c in v.characters.values() if c.alive and c.id != v.player.id]
        for c in sorted(people, key=lambda c: -c.prestige):
            ins, rig = c.estimates.get("insight"), c.estimates.get("rigor")
            table.add_row(
                c.name,
                str(c.age),
                c.position.value,
                v.universities[c.university_id].name if c.university_id else "—",
                c.discipline_id,
                f"{c.prestige:.0f}",
                f"{ins.mean:.0f} ± {ins.sd:.0f}" if ins else "?",
                f"{rig.mean:.0f} ± {rig.sd:.0f}" if rig else "?",
                ", ".join(c.traits),
                key=c.id,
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

        self.push_screen(DecisionScreen(decision), done)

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
        elif event.data_table.id == "findings" and key:
            f = self.view_.findings.get(key)
            if f is not None and f.held:
                self._command(PublishFinding(finding_id=key))

    def on_button_pressed(self, event: Button.Pressed) -> None:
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
