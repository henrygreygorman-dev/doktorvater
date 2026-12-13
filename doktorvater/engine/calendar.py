"""The three-term academic calendar."""

from __future__ import annotations

from enum import IntEnum

from pydantic import BaseModel, ConfigDict

TERMS_PER_YEAR = 3


class Term(IntEnum):
    WINTER = 0  # teaching
    SUMMER = 1  # teaching
    VACATION = 2


TERM_NAMES = {Term.WINTER: "Winter term", Term.SUMMER: "Summer term", Term.VACATION: "Vacation"}


class GameDate(BaseModel):
    model_config = ConfigDict(frozen=True)

    year: int
    term: Term

    @property
    def index(self) -> int:
        """Absolute term count, for ordering and arithmetic."""
        return self.year * TERMS_PER_YEAR + int(self.term)

    @property
    def is_teaching(self) -> bool:
        return self.term != Term.VACATION

    @property
    def is_year_end(self) -> bool:
        return self.term == Term.VACATION

    def next(self) -> GameDate:
        if self.term == Term.VACATION:
            return GameDate(year=self.year + 1, term=Term.WINTER)
        return GameDate(year=self.year, term=Term(int(self.term) + 1))

    def __str__(self) -> str:
        return f"{TERM_NAMES[self.term]} {self.year}"
