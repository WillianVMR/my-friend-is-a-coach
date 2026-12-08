"""The coach's model providers, each behind the neutral contract (spec 15).

`configured_provider` gives the provider the settings name. Nothing is built
before it is called, so the application starts without a provider or a key.
"""

from app.chat.contract import ChatProvider, ProviderNotConfigured
from app.chat.providers.anthropic import provider_from
from app.settings import Settings


def configured_provider(settings: Settings) -> ChatProvider:
    """The provider the settings name, on a client of its own; `ProviderNotConfigured`
    when no provider is set or its key is missing."""
    if settings.coach_provider != "anthropic" or settings.anthropic_api_key is None:
        raise ProviderNotConfigured()
    return provider_from(settings, settings.anthropic_api_key)
