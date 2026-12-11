"""The provider the settings name, and where the provider's library may be imported.

Nothing here asks a provider anything: the provider built from the settings is
looked at, never called, since its client would reach the real network.
"""

import ast
from pathlib import Path

import pytest

from app.chat.contract import ProviderNotConfigured
from app.chat.providers import configured_provider
from app.chat.providers.anthropic import AnthropicProvider
from tests.conftest import make_settings

MADE_UP_KEY = "a-made-up-anthropic-key-for-the-tests"


def test_the_anthropic_provider_is_built_from_the_settings() -> None:
    settings = make_settings(
        coach_provider="anthropic",
        anthropic_api_key=MADE_UP_KEY,
        coach_model="claude-made-up-model",
        coach_effort="medium",
        coach_fallbacks=False,
        coach_turn_seconds=120,
    )

    provider = configured_provider(settings)

    assert isinstance(provider, AnthropicProvider)
    assert provider.name == "anthropic"
    assert provider.model == "claude-made-up-model"
    assert provider.effort == "medium"
    assert provider.fallbacks is False
    client = provider.client
    assert client.api_key == MADE_UP_KEY
    # The library's own retries are kept.
    assert client.max_retries == 2
    # One call cannot outlast the turn's bound by much: no read waits longer than it.
    timeout = client.timeout
    assert not isinstance(timeout, float | None)
    assert timeout.read == 120
    assert timeout.connect == 5


def test_the_defaults_give_the_default_model_effort_and_fallback() -> None:
    provider = configured_provider(
        make_settings(coach_provider="anthropic", anthropic_api_key=MADE_UP_KEY)
    )

    assert isinstance(provider, AnthropicProvider)
    assert provider.model == "claude-fable-5-2"
    assert provider.effort == "high"
    assert provider.fallbacks is True


@pytest.mark.parametrize(
    "values",
    [
        {},
        {"coach_provider": "anthropic"},
        {"anthropic_api_key": MADE_UP_KEY},
        {"coach_provider": "anthropic", "anthropic_api_key": ""},
    ],
)
def test_without_a_provider_or_a_key_the_coach_is_not_configured(values: dict[str, str]) -> None:
    with pytest.raises(ProviderNotConfigured):
        configured_provider(make_settings(**values))


APP = Path(__file__).resolve().parents[3] / "app"
PROVIDERS = APP / "chat" / "providers"


def imports_anthropic(path: Path) -> bool:
    for node in ast.walk(ast.parse(path.read_text(), filename=str(path))):
        if isinstance(node, ast.Import):
            if any(alias.name.split(".")[0] == "anthropic" for alias in node.names):
                return True
        elif (
            isinstance(node, ast.ImportFrom)
            and node.level == 0
            and node.module is not None
            and node.module.split(".")[0] == "anthropic"
        ):
            return True
    return False


def test_only_the_providers_import_the_provider_library() -> None:
    files = sorted(APP.rglob("*.py"))
    assert len(files) > 50, "the application's code was not found"
    importing = [path.relative_to(APP) for path in files if imports_anthropic(path)]

    assert importing, "the adapter imports the library"
    for path in importing:
        assert (APP / path).is_relative_to(PROVIDERS), f"{path} imports anthropic"


def test_the_check_of_imports_sees_every_form_of_import(tmp_path: Path) -> None:
    for number, line in enumerate(
        [
            "import anthropic",
            "import anthropic.types",
            "from anthropic import Anthropic",
            "from anthropic.types.beta import BetaMessage",
            "def f() -> None:\n    import anthropic",
        ]
    ):
        path = tmp_path / f"case_{number}.py"
        path.write_text(line + "\n")
        assert imports_anthropic(path), line
    ours = tmp_path / "ours.py"
    ours.write_text("from app.chat.providers.anthropic import AnthropicProvider\n")
    assert not imports_anthropic(ours)
