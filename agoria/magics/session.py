"""Per-problem conversation session, held in memory for the notebook lifetime."""

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Message:
    role: str   # "user" or "assistant"
    content: str


@dataclass
class ProblemSession:
    """Holds the conversation history for one problem."""
    problem_text: str
    book_slug: Optional[str] = None
    chapter: Optional[int] = None
    exercise: Optional[str] = None
    history: list[Message] = field(default_factory=list)
    hints_used: int = 0
    unlocked: bool = False

    def add_user(self, text: str) -> None:
        self.history.append(Message("user", text))

    def add_assistant(self, text: str) -> None:
        self.history.append(Message("assistant", text))

    def as_messages(self) -> list[dict]:
        return [{"role": m.role, "content": m.content} for m in self.history]

    def reset(self, problem_text: str, **kwargs) -> None:
        self.__init__(problem_text=problem_text, **kwargs)
