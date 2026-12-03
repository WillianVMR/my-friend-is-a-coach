"""How a phase's override is laid over the base file: one pure function on parsed data."""

import copy

from app.methodology.phases import merge


def test_a_key_the_override_does_not_name_is_kept() -> None:
    assert merge({"a": 1, "b": 2}, {}) == {"a": 1, "b": 2}


def test_a_key_only_the_override_names_is_added() -> None:
    assert merge({"a": 1}, {"b": 2}) == {"a": 1, "b": 2}


def test_a_number_or_a_text_is_replaced() -> None:
    assert merge({"a": 1, "b": "x"}, {"a": 2, "b": "y"}) == {"a": 2, "b": "y"}


def test_mappings_are_merged_key_by_key_at_every_depth() -> None:
    base = {"zones": {"low": {"target": 0.7, "min": 0.6}, "high": {"target": 0.1}}, "other": 1}
    override = {"zones": {"low": {"target": 0.75}}}

    assert merge(base, override) == {
        "zones": {"low": {"target": 0.75, "min": 0.6}, "high": {"target": 0.1}},
        "other": 1,
    }


def test_a_list_is_replaced_whole_never_merged_item_by_item() -> None:
    base = {"constraints": [{"rule": "a", "value": 1}, {"rule": "b"}]}
    override = {"constraints": [{"rule": "a", "value": 2}]}

    assert merge(base, override) == {"constraints": [{"rule": "a", "value": 2}]}


def test_a_list_inside_a_merged_mapping_is_replaced_whole() -> None:
    base = {"key_sessions": {"per_week": {"min": 1, "max": 2}, "templates": [{"id": "x"}]}}
    override = {"key_sessions": {"templates": [{"id": "y"}, {"id": "z"}]}}

    assert merge(base, override) == {
        "key_sessions": {"per_week": {"min": 1, "max": 2}, "templates": [{"id": "y"}, {"id": "z"}]}
    }


def test_a_mapping_replaces_a_value_that_is_not_one_and_the_other_way_round() -> None:
    assert merge({"a": 1, "b": {"c": 2}}, {"a": {"c": 3}, "b": 4}) == {"a": {"c": 3}, "b": 4}


def test_an_empty_mapping_in_the_override_changes_nothing_below_it() -> None:
    assert merge({"a": {"b": 1}}, {"a": {}}) == {"a": {"b": 1}}


def test_a_primitive_is_replaced_whole_when_its_strategy_changes() -> None:
    # Spec 9.3: the taper phase names another load progression; the base's
    # params are not the taper's.
    base = {
        "weekly_load": {
            "strategy": "step_cycle",
            "params": {"build_weeks": 3, "recovery_weeks": 1, "increase": 0.06},
        }
    }
    override = {"weekly_load": {"strategy": "taper", "params": {"weeks": 2}}}

    assert merge(base, override) == {"weekly_load": {"strategy": "taper", "params": {"weeks": 2}}}


def test_a_primitive_is_replaced_whole_when_its_strategy_stays() -> None:
    base = {
        "weekly_load": {"strategy": "step_cycle", "params": {"build_weeks": 3, "increase": 0.06}}
    }
    override = {"weekly_load": {"strategy": "step_cycle", "params": {"build_weeks": 2}}}

    assert merge(base, override) == {
        "weekly_load": {"strategy": "step_cycle", "params": {"build_weeks": 2}}
    }


def test_neither_input_is_changed() -> None:
    base = {"a": {"b": {"c": 1}, "d": [1, 2]}, "e": 1}
    override = {"a": {"b": {"c": 2}, "d": [3]}, "f": 2}
    base_before, override_before = copy.deepcopy(base), copy.deepcopy(override)

    merged = merge(base, override)
    merged["a"]["b"]["c"] = 99

    assert base == base_before
    assert override == override_before
