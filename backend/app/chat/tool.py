"""A tool of the coach, as the loop sees it (spec 15; step C1 of the coach).

A tool has a name, a description, a Pydantic model of its arguments (the spec a
provider is told about is made from it by `closed_schema`), a fixed label the
screen shows while it runs ("Reading your week"), and a function that takes a
`ToolContext` and the validated arguments and returns a Pydantic model, sent to
the model as JSON. The model of the arguments forbids fields it does not name,
as the schema a provider is told about does.

A tool reads; one may draft (the draft of a week's brief, step C3 of the coach);
none stores. It may refuse with `ToolRefusal` and a fixed sentence of its own
("No such session"), which the model is shown as an error result. A tool marked
`once_an_answer` runs at most once in one answer of the model: the loop answers
a second call of it in the same answer without running it.

The tools of a turn are a `Registry`: ordered, unchangeable, looked up by name.
"""

import uuid
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass
from datetime import datetime
from types import MappingProxyType
from typing import Any

from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.chat.contract import ToolSpec, closed_schema
from app.methodology.loader import LoadedMethodology
from app.methodology.threshold_tests import LoadedThresholdTests


@dataclass(frozen=True)
class ToolContext:
    """What a tool is given for one call, built by the loop: a short database session of
    its own, the athlete's id, now (from the loop's clock), the installed
    methodologies (`app.state.methodologies`) and the threshold tests
    (`app.state.threshold_tests`, step 16 of stage 3, part 2), handed on untouched."""

    session: Session
    athlete_id: uuid.UUID
    now: datetime
    methodologies: Mapping[str, LoadedMethodology]
    threshold_tests: LoadedThresholdTests


class ToolRefusal(Exception):
    """A tool refuses the call with a fixed sentence of its own, which carries no value."""

    def __init__(self, sentence: str) -> None:
        if not isinstance(sentence, str) or not sentence:
            raise ValueError("a tool refuses with a sentence")
        super().__init__(sentence)
        self.sentence = sentence


@dataclass(frozen=True)
class Tool[A: BaseModel]:
    """A tool: its name, what it does, the model of its arguments, the label shown while
    it runs, the function that runs it, and whether it runs at most once in one answer of
    the model."""

    name: str
    description: str
    arguments: type[A]
    label: str
    run: Callable[[ToolContext, A], BaseModel]
    once_an_answer: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.label, str) or not self.label:
            raise ValueError("a tool has a label to show")
        if self.arguments.model_config.get("extra") != "forbid":
            raise ValueError("a tool's arguments forbid the fields they do not name")
        # Refuses a name or a description a provider would not take.
        self.spec  # noqa: B018

    @property
    def spec(self) -> ToolSpec:
        """The tool as a provider is told about it."""
        return ToolSpec(
            name=self.name, description=self.description, schema=closed_schema(self.arguments)
        )


class Registry(Mapping[str, Tool[Any]]):
    """The tools of a turn by name, in the order they were given. It cannot be changed.
    Two tools of one name are refused with a ValueError."""

    def __init__(self, tools: Iterable[Tool[Any]]) -> None:
        by_name: dict[str, Tool[Any]] = {}
        for tool in tools:
            if tool.name in by_name:
                raise ValueError(f"two tools are named {tool.name}")
            by_name[tool.name] = tool
        self._by_name = MappingProxyType(by_name)
        self._specs = tuple(tool.spec for tool in by_name.values())

    def __getitem__(self, name: str) -> Tool[Any]:
        return self._by_name[name]

    def __iter__(self) -> Iterator[str]:
        return iter(self._by_name)

    def __len__(self) -> int:
        return len(self._by_name)

    @property
    def specs(self) -> tuple[ToolSpec, ...]:
        """Every tool as a provider is told about it, in order."""
        return self._specs
