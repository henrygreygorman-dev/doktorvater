"""The browser's bridge to the engine: JSON in, JSON out.

Runs inside Pyodide (or plain CPython, for tests). It holds one ``Session`` and
exposes it as strings so the page's worker never touches Python objects. Like the
terminal UI it reads the game only through ``Session.view()``, so hidden values
stay hidden; the save text is the full state, as saves always are.
"""

from __future__ import annotations

import json

from pydantic import TypeAdapter, ValidationError

from doktorvater import bookmarks as bm
from doktorvater.engine import Session
from doktorvater.engine.commands import Command, CommandError
from doktorvater.engine.content import Content, load_content
from doktorvater.engine.glossary import glossary
from doktorvater.engine.save import SaveError, from_json

_COMMAND = TypeAdapter(Command)


class WebGame:
    def __init__(self, content: Content | None = None) -> None:
        self.content = content or load_content()
        self.session: Session | None = None
        self._log_sent = 0

    # --- lifecycle -------------------------------------------------------------
    def bookmarks(self) -> str:
        """Where a game can start (10, M11.4): the start screen's list. ``prerun``: the world is played up to the
        year first, which takes a while the first time."""
        out = []
        for b in self.content.scenario.bookmarks:
            f = b.founder or self.content.scenario.founder
            out.append({"id": b.id, "name": b.name, "year": b.year, "description": b.description.strip(),
                        "founder": f.name, "discipline": self.content.disciplines[f.discipline_id].name,
                        "university": self.content.universities[f.university_id].name,
                        "prerun": bm.needs_prerun(self.content, b.id)})
        return json.dumps(out, ensure_ascii=False)

    def new(self, seed: int, bookmark_id: str | None = None) -> str:
        self.session = Session(self.content, bm.start(self.content, int(seed), bookmark_id or None))
        self._log_sent = 0
        return self.view()

    def load(self, text: str) -> str:
        """Load a save. One made with older content is adopted, with a warning."""
        state = from_json(text)
        warning = None
        if state.content_fingerprint != self.content.fingerprint:
            state.content_fingerprint = self.content.fingerprint
            warning = ("This save was made with an older version of the game's content. It loads, but the run "
                       "won't replay exactly.")
        self.session = Session(self.content, state)
        self._log_sent = 0
        return json.dumps({"view": json.loads(self.view()), "warning": warning})

    def save(self) -> str:
        return self._s.save_json()

    # --- reading ---------------------------------------------------------------
    @property
    def _s(self) -> Session:
        if self.session is None:
            raise RuntimeError("no game")
        return self.session

    def meta(self) -> str:
        r = self.content.balance.research
        return json.dumps({
            "rush_threshold": r.rush_threshold,
            "glossary": glossary(self.content),  # hover text for traits and backgrounds
            "epigraphs": {k: e.model_dump() for k, e in self.content.epigraphs.items()},
        }, ensure_ascii=False)

    def view(self) -> str:
        """The full player view. The log carries only entries not sent before (``log_from`` says where they start)."""
        v = self._s.view(log_tail=None)
        data = v.model_dump(mode="json", exclude={"log"})
        data["log_from"] = self._log_sent
        data["log"] = [e.model_dump(mode="json") for e in v.log[self._log_sent:]]
        self._log_sent = len(v.log)
        return json.dumps(data, ensure_ascii=False)

    def person(self, character_id: str) -> str:
        """What the player knows about one person, and what they can do with them (the drawer, 10 M9.1)."""
        try:
            return self._s.person(character_id).model_dump_json()
        except KeyError:
            return json.dumps(None)

    def tick(self) -> str:
        """What auto-advance needs between terms: the date, whether it can go on, and the new log entries."""
        s = self._s
        log = s.log_since(self._log_sent)
        data = {
            "date_label": s.date_label,
            "can_advance": s.can_advance,
            "game_over": s.game_over,
            "log_from": self._log_sent,
            "log": [e.model_dump(mode="json") for e in log],
        }
        self._log_sent += len(log)
        return json.dumps(data, ensure_ascii=False)

    # --- acting ----------------------------------------------------------------
    def command(self, text: str) -> str:
        """Apply one command (JSON with a ``type``). Returns {"ok": true} or {"ok": false, "error": "..."}."""
        try:
            cmd = _COMMAND.validate_json(text)
            self._s.command(cmd)
        except (CommandError, ValidationError, ValueError) as e:
            return json.dumps({"ok": False, "error": str(e).splitlines()[0]})
        return json.dumps({"ok": True})

    def advance(self, terms: int = 1) -> str:
        r = self._s.advance(int(terms))
        return json.dumps({"terms": r.terms, "stopped_because": r.stopped_because})


__all__ = ["WebGame", "SaveError"]
