"""atlas/v2/llm.py: placeholder only until Atlas Copco approves a model (sachi.md Task 7, parent rule 4)."""
import pytest

from atlas.v2 import llm


def test_placeholder_is_the_default(monkeypatch):
    monkeypatch.delenv(llm.ENV_VAR, raising=False)
    assert llm.provider() == "placeholder" and llm.is_placeholder()
    assert llm.complete("Summarise Acme Oy's revenue") == llm.PLACEHOLDER_TEXT


def test_prompt_is_not_echoed_or_sent(monkeypatch):
    monkeypatch.delenv(llm.ENV_VAR, raising=False)
    import socket
    monkeypatch.setattr(socket, "socket", lambda *a, **k: (_ for _ in ()).throw(AssertionError("network used")))
    out = llm.complete("secret company data 12345")
    assert "12345" not in out


def test_unapproved_provider_is_an_error(monkeypatch):
    monkeypatch.setenv(llm.ENV_VAR, "openai")
    with pytest.raises(llm.ProviderNotApproved, match="not an approved provider"):
        llm.complete("x")


def test_prompt_must_be_text(monkeypatch):
    monkeypatch.delenv(llm.ENV_VAR, raising=False)
    with pytest.raises(TypeError):
        llm.complete(None)
