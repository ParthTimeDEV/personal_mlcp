"""The AI layer for Version 2: one function, complete(prompt) -> str.

Owner: Sachi (sachi.md Task 7).

Until Atlas Copco approves a model (parent rule 4), the only provider is "placeholder": it returns fixed text
and sends nothing anywhere. No company data leaves the machine.

    complete(prompt) -> str          the model's answer (today: PLACEHOLDER_TEXT)
    provider() -> str                the active provider name, from ATLAS_LLM_PROVIDER (default "placeholder")
    is_placeholder() -> bool         True while no real model is in use; callers skip model-only steps

A real provider is added here only after approval, with its key read from .env. Asking for a provider that is
not in PROVIDERS is an error, never a silent switch to the placeholder.
"""
from __future__ import annotations

import os

PLACEHOLDER = "placeholder"
PLACEHOLDER_TEXT = "[no AI model approved yet: this text is a placeholder]"
PROVIDERS = (PLACEHOLDER,)
ENV_VAR = "ATLAS_LLM_PROVIDER"


class ProviderNotApproved(RuntimeError):
    """ATLAS_LLM_PROVIDER names a provider that has not been approved and added here."""


def provider() -> str:
    name = (os.environ.get(ENV_VAR) or PLACEHOLDER).strip().lower()
    if name not in PROVIDERS:
        raise ProviderNotApproved(
            f"{ENV_VAR}={name!r} is not an approved provider; approved: {', '.join(PROVIDERS)}. "
            "A real model is added only after Atlas Copco approves it.")
    return name


def is_placeholder() -> bool:
    return provider() == PLACEHOLDER


def complete(prompt: str) -> str:
    """The model's answer to `prompt`. With the placeholder provider the prompt is not used or sent anywhere."""
    if not isinstance(prompt, str):
        raise TypeError("prompt must be a string")
    name = provider()
    if name == PLACEHOLDER:
        return PLACEHOLDER_TEXT
    raise ProviderNotApproved(name)          # unreachable until a second provider is added to PROVIDERS
