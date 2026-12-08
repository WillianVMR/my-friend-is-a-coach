"""A tool of the coach and the registry of a turn (spec 15). Every tool is made up."""

from datetime import date
from typing import Any

import pytest
from pydantic import BaseModel, ConfigDict

from app.chat.contract import ToolSpec
from app.chat.tool import Registry, Tool, ToolContext, ToolRefusal


class DayArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")

    day: date


class Load(BaseModel):
    load: int


def read_load(context: ToolContext, arguments: DayArguments) -> Load:
    return Load(load=42)


def a_tool(name: str = "get_week", **values: Any) -> Tool[Any]:
    values.setdefault("description", "The week that holds a day.")
    values.setdefault("arguments", DayArguments)
    values.setdefault("label", "Reading your week")
    values.setdefault("run", read_load)
    return Tool(name=name, **values)


def test_a_tool_is_told_to_a_provider_with_the_closed_schema_of_its_arguments() -> None:
    assert a_tool().spec == ToolSpec(
        name="get_week",
        description="The week that holds a day.",
        schema={
            "type": "object",
            "title": "DayArguments",
            "properties": {"day": {"type": "string", "format": "date", "title": "Day"}},
            "required": ["day"],
            "additionalProperties": False,
        },
    )


def test_a_tool_has_a_label() -> None:
    with pytest.raises(ValueError, match="a tool has a label to show"):
        a_tool(label="")


def test_a_tools_arguments_forbid_the_fields_they_do_not_name() -> None:
    class Loose(BaseModel):
        day: date

    with pytest.raises(ValueError, match="a tool's arguments forbid the fields they do not name"):
        a_tool(arguments=Loose)


def test_a_tool_with_a_name_a_provider_would_not_take_is_refused() -> None:
    with pytest.raises(ValueError, match="a tool's name"):
        a_tool(name="get week")


def test_a_refusal_carries_its_sentence() -> None:
    assert ToolRefusal("No such session").sentence == "No such session"
    with pytest.raises(ValueError, match="a tool refuses with a sentence"):
        ToolRefusal("")


def test_a_registry_keeps_its_tools_in_order_and_finds_them_by_name() -> None:
    week, plan, activity = a_tool("get_week"), a_tool("get_plan"), a_tool("get_activity")

    registry = Registry([week, plan, activity])

    assert list(registry) == ["get_week", "get_plan", "get_activity"]
    assert registry["get_plan"] is plan
    assert registry.get("get_nothing") is None
    assert len(registry) == 3
    assert registry.specs == (week.spec, plan.spec, activity.spec)


def test_two_tools_of_one_name_are_refused() -> None:
    with pytest.raises(ValueError, match="two tools are named get_week"):
        Registry([a_tool("get_week"), a_tool("get_plan"), a_tool("get_week")])


def test_a_registry_cannot_be_changed() -> None:
    tools = [a_tool("get_week")]
    registry = Registry(tools)
    tools.append(a_tool("get_plan"))

    assert list(registry) == ["get_week"]
    with pytest.raises(TypeError):
        registry["get_plan"] = a_tool("get_plan")  # type: ignore[index]
